export class ApiError extends Error {
    constructor(code, message) {
        super(message)
        this.name = 'ApiError'
        this.code = code
    }
}

export function toPlainError(err) {
    return err instanceof ApiError ? { code: err.code, message: err.message } : { code: 'UNEXPECTED', message: 'Something went wrong in the browser' }
}