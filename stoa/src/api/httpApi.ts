import { ApiError } from "./errors"
import {
    isErrorCode,
    isInquiryResult,
    isJobSnapshot
} from './types'
import type {
    InquiryResult,
    JobSnapshot
} from './types'

const JOB_TIMEOUT_MS = 10_000

export function errorFromResponse(status: number, body: unknown): ApiError {
    if (status === 502 && body === null) {
        return new ApiError('NETWORK_ERROR', 'Could not reach Agora.')
    }

    if (typeof body === 'object' && body !== null) {
        if ('message' in body && typeof body.message === 'string') {
            const code = 'code' in body && isErrorCode(body.code) ? body.code : 'INTERNAL_ERROR'
            return new ApiError(code, body.message)
        }

        if ('detail' in body && Array.isArray(body.detail)) {
            return new ApiError('INVALID_REQUEST', 'Please enter a question of 1 to 4,000 characters.')
        }
    }

    return new ApiError('INTERNAL_ERROR', `Agora replied with an error (status ${status}).`)
}

export function validateResult(body: unknown): InquiryResult {
    if (isInquiryResult(body)) {
        return { kind: body.kind, text: body.text }
    }
    throw new ApiError('INTERNAL_ERROR', 'Agora sent a reply the page could not read.')
}

export function validateJob(body: unknown, requestId: string): JobSnapshot {
    if (isJobSnapshot(body) && body.job_id === requestId) {
        return body;
    }

    throw new ApiError(
        'INTERNAL_ERROR',
        'Agora sent a job reply the page could not read.',
    );
}

async function fetchJson(
    url: string,
    init: RequestInit,
    timeoutMs: number,
): Promise<unknown> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    try {
        const response = await fetch(url, {
            ...init,
            signal: controller.signal,
        });
        const body: unknown = await response.json().catch(() => null);

        if (!response.ok) {
            throw errorFromResponse(response.status, body);
        }

        return body;
    } catch (err) {
        // already readable: the server's own error, passed on unchanged
        if (err instanceof ApiError) {
            throw err;
        }

        if (controller.signal.aborted) {
            throw new ApiError('TIMEOUT', 'Agora took too long to reply.');
        }

        if (err instanceof DOMException && err.name === 'AbortError') {
            throw new ApiError('TIMEOUT', 'Agora took too long to reply.');
        }

        throw new ApiError('NETWORK_ERROR', 'Could not reach Agora.');
    } finally {
        clearTimeout(timer);
    }
}

export async function postInquiry(
    prompt: string,
    { timeoutMs = 180_000 }: { timeoutMs?: number } = {},
): Promise<InquiryResult> {
    const body = await fetchJson(
        '/api/inquiry',
        {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ prompt }),
        },
        timeoutMs,
    );

    return validateResult(body);
}

export async function createJob(
    requestId: string,
    prompt: string,
    { timeoutMs = JOB_TIMEOUT_MS }: { timeoutMs?: number } = {},
): Promise<JobSnapshot> {
    const body = await fetchJson(
        '/api/jobs',
        {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ request_id: requestId, prompt }),
        },
        timeoutMs,
    );

    return validateJob(body, requestId);
}

export async function getJob(
    requestId: string,
    { timeoutMs = JOB_TIMEOUT_MS }: { timeoutMs?: number } = {},
): Promise<JobSnapshot> {
    const url = `/api/jobs/${encodeURIComponent(requestId)}`;
    const body = await fetchJson(url, { method: 'GET' }, timeoutMs);

    return validateJob(body, requestId);
}