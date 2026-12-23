import { ApiError } from './errors'

const wait = (ms) => new Promise((r) => setTimeout(r, ms))

function finishedJob(requestId, prompt) {
    if (prompt.includes('#fail')) {
        return {
            job_id: requestId,
            status: 'failed',
            result: null,
            error: {
                code: 'INTERNAL_ERROR',
                message: 'Agora could not answer.',
            },
        };
    }

    const result = prompt.includes('#deny')
        ? {
            kind: 'message',
            text: 'That is outside philosophy.',
        }
        : {
            kind: 'translation',
            text: `Fake translation of: ${prompt}\n\nSecond paragraph.`,
        };

    return {
        job_id: requestId,
        status: 'succeeded',
        result,
        error: null,
    };
}

export function createFakeApi({ latencyMs = 1200 } = {}) {
    const calls = {
        postInquiry: 0,
        createJob: 0,
        getJob: 0,
    };
    const jobs = new Map(); // requestId -> { prompt, reads }

    return {
        calls,

        async postInquiry(prompt) {
            calls.postInquiry += 1;
            await wait(latencyMs);

            if (prompt.includes('#fail')) {
                throw new ApiError('INTERNAL_ERROR', 'Agora could not answer.');
            }

            if (prompt.includes('#deny')) {
                return {
                    kind: 'message',
                    text: 'That is outside philosophy.',
                };
            }

            return {
                kind: 'answer',
                text: `Fake answer to: ${prompt}\n\nSecond paragraph.`,
            };
        },

        async createJob(requestId, prompt) {
            calls.createJob += 1;
            await wait(latencyMs);

            if (!jobs.has(requestId)) {
                jobs.set(requestId, { prompt, reads: 0 });
            }

            return {
                job_id: requestId,
                status: 'queued',
                result: null,
                error: null,
            };
        },

        async getJob(requestId) {
            calls.getJob += 1;
            await wait(latencyMs);

            const job = jobs.get(requestId);
            if (!job) {
                throw new ApiError(
                    'JOB_NOT_FOUND',
                    'This server has no record of that job.'
                );
            }

            job.reads += 1;
            if (job.reads === 1) {
                return {
                    job_id: requestId,
                    status: 'running',
                    result: null,
                    error: null,
                };
            }

            return finishedJob(requestId, job.prompt);
        },
    };
}