export const RESULT_KINDS = ['translation', 'answer', 'message'] as const
export type ResultKind = (typeof RESULT_KINDS)[number]
export type Phase =
    | 'idle'
    | 'submitting'
    | 'observing'
    | 'succeeded'
    | 'failed'
    | 'observationError'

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
export type UnfinishedJobStatus = 'queued' | 'running'

export type JobSnapshot =
    | {
        job_id: string;
        status: UnfinishedJobStatus;
        result: null;
        error: null;
    }
    | {
        job_id: string;
        status: 'succeeded';
        result: InquiryResult;
        error: null;
    }
    | {
        job_id: string;
        status: 'failed';
        result: null;
        error: PlainError;
    }

export function isPlainError(value: unknown): value is PlainError {
    return (
        typeof value === 'object' &&
        value !== null &&
        'code' in value &&
        isErrorCode(value.code) &&
        'message' in value &&
        typeof value.message === 'string'
    );
}

export function isJobSnapshot(value: unknown): value is JobSnapshot {
    if (typeof value !== 'object' || value === null) return false;
    if (!('job_id' in value) || typeof value.job_id !== 'string') return false;
    if (!('status' in value) || !('result' in value) || !('error' in value)) {
        return false;
    }

    const { status, result, error } = value;

    if (status === 'queued' || status === 'running') {
        return result === null && error === null;
    }

    if (status === 'succeeded') {
        return isInquiryResult(result) && error === null;
    }

    if (status === 'failed') {
        return result === null && isPlainError(error);
    }

    return false;
}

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