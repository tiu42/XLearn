import { useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import { toApiError } from '@/lib/problem'

import { refreshLists } from '@/features/authoring/api'

import type { Attachment } from './AttachmentList'

export type SavedAttachments = {
  attachments: Attachment[]
  /** Of the course, when they are its files. */
  hasUnpublishedChanges?: boolean
}

export type AttachmentItem = { mediaId: string; title?: string | null }

export type AttachmentOwner = { courseId: string } | { lessonId: string }

/** Saves the whole list of a course or a lesson; learners of a published course get it with its next
 * publishing. */
export function useSaveAttachments(owner: AttachmentOwner) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (items: AttachmentItem[]): Promise<SavedAttachments> => {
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
      return {
        attachments: data.attachments,
        hasUnpublishedChanges:
          'hasUnpublishedChanges' in data ? data.hasUnpublishedChanges : undefined,
      }
    },
    onSuccess: () => {
      // What learners and previews show; an open form keeps what it has.
      for (const queryKey of [['course'], ['lesson'], ['authoring', 'preview']]) {
        void queryClient.invalidateQueries({ queryKey })
      }
      refreshLists(queryClient)
    },
  })
}
