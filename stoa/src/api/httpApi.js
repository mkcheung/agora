import { ApiError } from "./errors"

export async function postInquiry(prompt, { timeoutsMs = 180_000 } = {}) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), timeoutMs)
    try {
        const response = await fetch('/api/inquiry', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt }),
            signal: controller.signal
        })
        const body = await response.json().catch(() => null)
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

        if (err.name === 'AbortError') {
            throw new ApiError('TIMEOUT', 'Agora took too long to reply.');
        }

        throw new ApiError('NETWORK_ERROR', 'Could not reach Agora.');
    } finally {
        clearTimeout(timer)
    }
}