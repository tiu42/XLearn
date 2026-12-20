import { api } from '@/lib/api'
import type { components } from '@/lib/api-client/client'
import { toApiError } from '@/lib/problem'

export type CheckpointMarker = components['schemas']['CheckpointMarker']
export type CheckpointState = CheckpointMarker['state']
export type CheckpointQuestion = components['schemas']['CheckpointQuestion']
export type AttemptFeedback = components['schemas']['AttemptFeedback']
export type AttemptSubmit = components['schemas']['AttemptSubmit']

/** UC-05 step 4. Not cached: the server gives it out only once the video has got there. */
export async function fetchCheckpointQuestion(checkpointId: string): Promise<CheckpointQuestion> {
  const { data, error, response } = await api.GET('/video-checkpoints/{checkpointId}/question', {
    params: { path: { checkpointId } },
  })
  if (!data) throw toApiError(response, error)
  return data
}

/** UC-05 step 5. Safe to send again with the same attemptId (3b). */
export async function answerCheckpoint(
  checkpointId: string,
  body: AttemptSubmit,
): Promise<AttemptFeedback> {
  const { data, error, response } = await api.POST('/video-checkpoints/{checkpointId}/attempts', {
    params: { path: { checkpointId } },
    body,
  })
  if (!data) throw toApiError(response, error)
  return data
}
