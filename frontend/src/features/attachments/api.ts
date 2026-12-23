import { useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import { toApiError } from '@/lib/problem'

import type { Attachment } from './AttachmentList'

export type AttachmentItem = { mediaId: string; title?: string | null }

export type AttachmentOwner = { courseId: string } | { lessonId: string }

/** Saves the whole list of a course or a lesson; it reaches learners at once. */
export function useSaveAttachments(owner: AttachmentOwner) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (items: AttachmentItem[]): Promise<Attachment[]> => {
      const body = { items }
      const { data, error, response } =
        'courseId' in owner
          ? await api.PUT('/courses/{courseId}/attachments', {
              params: { path: { courseId: owner.courseId } },
              body,
            })
          : await api.PUT('/lessons/{lessonId}/attachments', {
              params: { path: { lessonId: owner.lessonId } },
              body,
            })
      if (!data) throw toApiError(response, error)
      return data.attachments
    },
    onSuccess: () => {
      // What learners and previews show; an open form keeps what it has.
      for (const queryKey of [['course'], ['lesson'], ['authoring', 'preview']]) {
        void queryClient.invalidateQueries({ queryKey })
      }
    },
  })
}
