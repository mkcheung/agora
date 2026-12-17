import { ApiError } from "./errors"
import {
    isErrorCode,
    isInquiryResult
} from './types'
import type {
    InquiryResult
} from './types'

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

export async function postInquiry(
    prompt: string,
    { timeoutMs = 180_000 }: { timeoutMs?: number } = {}
): Promise<InquiryResult> {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), timeoutMs)
    try {
        const response = await fetch('/api/inquiry', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt }),
            signal: controller.signal
        })
        const body: unknown = await response.json().catch(() => null)
        if (!response.ok) {
            throw errorFromResponse(response.status, body)
        }
        return validateResult(body)
    } catch (err) {

        // check first: an abort while reading the body is hidden by .catch
        if (err instanceof ApiError) {
            throw err;
        }

        if (controller.signal.aborted) {
            throw new ApiError('TIMEOUT', 'Agora took too long to reply.');
        }

        if (
            err instanceof DOMException &&
            err.name === 'AbortError'
        ) {
            throw new ApiError('TIMEOUT', 'Agora took too long to reply.');
        }

        throw new ApiError('NETWORK_ERROR', 'Could not reach Agora.');
    } finally {
        clearTimeout(timer)
    }
}