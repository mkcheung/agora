import type {
    ErrorCode,
    PlainError
} from './types'
export class ApiError extends Error {
    readonly code: ErrorCode
    constructor(code: ErrorCode, message: string) {
        super(message)
        this.name = 'ApiError'
        this.code = code
    }
}

export function toPlainError(err: unknown): PlainError {
    return err instanceof ApiError ? { code: err.code, message: err.message } : { code: 'UNEXPECTED', message: 'Something went wrong in the browser' }
}