export const RESULT_KINDS = ['translation', 'answer', 'message'] as const
export type ResultKind = (typeof RESULT_KINDS)[number]
export type RequestStatus = 'idle' | 'loading' | 'succeeded' | 'failed'
export const ERROR_CODES = [
    'NETWORK_ERROR',
    'TIMEOUT',
    'INVALID_REQUEST',
    'INTERNAL_ERROR',
    'UNEXPECTED',
    'REQUEST_ID_CONFLICT',
    'BUSY',
    'JOB_NOT_FOUND',
] as const
export type ErrorCode = (typeof ERROR_CODES)[number]

export type InquiryResult =
    | { kind: 'translation'; text: string }
    | { kind: 'answer'; text: string }
    | { kind: 'message'; text: string }

export type PlainError = {
    code: ErrorCode
    message: string
}

export function isErrorCode(value: unknown): value is ErrorCode {
    return typeof value === 'string' && (ERROR_CODES as readonly string[]).includes(value)
}

export function isResultKind(value: unknown): value is ResultKind {
    return typeof value === 'string' && (RESULT_KINDS as readonly string[]).includes(value)
}

export function isInquiryResult(value: unknown): value is InquiryResult {
    return (
        typeof value === 'object' &&
        value !== null &&
        'kind' in value &&
        isResultKind(value.kind) &&
        'text' in value &&
        typeof value.text === 'string' &&
        value.text.trim() !== ''
    )
}