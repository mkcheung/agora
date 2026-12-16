export type ResultKind = 'translation' | 'answer' | 'message'
export type RequestStatus = 'idle' | 'loading' | 'suceeeded' | 'failed'
export type ErrorCode = 'INVALID_REQUEST' | 'INTERNAL_ERROR' | 'UNEXPECTED'

export type InquiryResult =
    | { kind: 'translation'; text: string }
    | { kind: 'answer'; text: string }
    | { kind: 'message'; text: string }

export type PlainError = {
    code: ErrorCode
    message: string
}