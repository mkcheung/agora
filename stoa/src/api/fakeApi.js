import { ApiError } from './errors'

// without this, #fail "works" for the wrong reason
const wait = (ms) => new Promise((r) => setTimeout(r, ms))

export function createFakeApi({ latencyMs = 1200 } = {}) {
    const calls = { postInquiry: 0 }

    return {
        calls,
        async postInquiry(prompt) {
            calls.postInquiry += 1
            await wait(latencyMs)

            if (prompt.includes('#fail')) {
                throw new ApiError('INTERNAL_ERROR', 'Agora could not answer.')
            }

            if (prompt.includes('#deny')) {
                return { kind: 'message', text: 'That is outside philosophy.' }
            }

            return {
                kind: 'answer',
                text: `Fake answer to:${prompt}\n\nSecond paragraph.`,
            }
        },
    }
}