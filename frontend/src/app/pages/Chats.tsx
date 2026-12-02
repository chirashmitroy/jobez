import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, Download, Paperclip, Send, Users } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api, downloadUrl, samePath, upload } from '../api/client'
import type { Conversation, CursorPage, Message, NumberedPage } from '../api/types'
import { useAction, useResource } from '../api/hooks'
import { useSession } from '../state/session'
import {
  Avatar,
  Button,
  EmptyState,
  ErrorState,
  Label,
  Skeleton,
  clockTime,
  inputClass,
  relativeDate,
} from '../ui/primitives'
import { useToast } from '../state/toast'

/**
 * Chat.
 *
 * Messages arrive two ways and both have to agree: the REST page on open, and
 * the WebSocket afterwards. The socket's payload is a different shape from the
 * REST one (conversation_id/sender_id vs conversation/sender), so it is mapped
 * on arrival rather than leaking two shapes into the render.
 *
 * Messages come newest-first from the API; the thread reads oldest-first, so
 * the list is reversed once here rather than everywhere it is used.
 */
export default function Chats() {
  const { conversationId } = useParams()
  const openId = conversationId ? Number(conversationId) : null
  const navigate = useNavigate()
  const toast = useToast()
  const { session, onMessage, subscribeConversation, unreadByConversation } = useSession()

  const conversations = useResource<NumberedPage<Conversation>>('/api/conversations/')
  const [tab, setTab] = useState<'DIRECT' | 'GROUP'>('DIRECT')
  const [draft, setDraft] = useState('')
  const [live, setLive] = useState<Message[]>([])
  const endRef = useRef<HTMLDivElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const thread = useResource<CursorPage<Message>>(
    openId ? `/api/conversations/${openId}/messages/` : null
  )

  const open = (conversations.data?.results ?? []).find((c) => c.conversation_id === openId)
  const list = (conversations.data?.results ?? []).filter((c) => c.kind === tab)

  // Messages for this conversation, oldest first, with anything the socket
  // delivered since the page was fetched.
  const messages = useMemo(() => {
    const fetched = [...(thread.data?.results ?? [])].reverse()
    const known = new Set(fetched.map((m) => m.id))
    const extra = live.filter((m) => m.conversation === openId && !known.has(m.id))
    return [...fetched, ...extra]
  }, [thread.data, live, openId])

  /**
   * The server echoes your own message back over the socket, so the POST
   * response and the socket frame are the same message arriving twice. Both
   * paths add by id, never blindly, or the sender sees a double.
   */
  const addMessage = useCallback((message: Message) => {
    setLive((previous) =>
      previous.some((m) => m.id === message.id) ? previous : [...previous, message]
    )
  }, [])

  // Subscribe and clear unread when a conversation opens.
  useEffect(() => {
    if (!openId) return
    setLive([])
    subscribeConversation(openId)
    api(`/api/conversations/${openId}/read/`, { method: 'POST' }).catch(() => {})
  }, [openId, subscribeConversation])

  // Live messages for whichever conversation is open.
  useEffect(() => {
    return onMessage((event) => {
      if (event.type !== 'message') return
      const payload = event.payload
      if (payload.conversation_id !== openId) return
      // The socket payload names its fields differently from the REST one
      // (conversation_id/sender_id vs conversation/sender), so map it here
      // rather than letting two shapes reach the render.
      addMessage({
        id: payload.id,
        conversation: payload.conversation_id,
        sender: payload.sender_id,
        sender_name: '',
        body: payload.body,
        has_attachment: payload.has_attachment,
        attachment_name: payload.attachment_name,
        risk_decision: (payload.risk_decision as Message['risk_decision']) ?? 'ALLOW',
        created_at: payload.created_at,
      })
      api(`/api/conversations/${openId}/read/`, { method: 'POST' }).catch(() => {})
    })
  }, [onMessage, openId, addMessage])

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end', behavior: messages.length > 20 ? 'auto' : 'smooth' })
  }, [messages.length, openId])

  const send = useAction(async () => {
    if (!openId || !draft.trim()) return
    const text = draft.trim()
    setDraft('')
    const created = await api<Message>(`/api/conversations/${openId}/messages/`, {
      method: 'POST',
      body: { body: text },
    })
    addMessage(created)
    if (created.risk_decision === 'WARN') {
      toast('That message was flagged. Never arrange payment outside JobEz.', 'error')
    }
    conversations.refetch()
    return created
  })

  const attach = useAction(async (file: File) => {
    if (!openId) return
    const created = await upload<Message>(`/api/conversations/${openId}/messages/`, {
      body: draft.trim(),
      attachment: file,
    })
    setDraft('')
    addMessage(created)
    toast('File sent — it is virus-scanned before it can be downloaded.', 'info')
    return created
  })

  const loadOlder = useCallback(async () => {
    const next = samePath(thread.data?.next ?? null)
    if (!next) return
    const page = await api<CursorPage<Message>>(next)
    thread.setData((previous) =>
      previous
        ? { ...page, results: [...previous.results, ...page.results] }
        : page
    )
  }, [thread])

  const title = (conversation: Conversation) =>
    conversation.kind === 'GROUP' ? conversation.name || 'Group' : conversation.name

  return (
    <div className="flex h-[calc(100vh-9rem)] border border-line bg-white">
      {/* List */}
      <div
        className={cn(
          'w-full shrink-0 flex-col border-r border-line md:flex md:w-72',
          openId ? 'hidden md:flex' : 'flex'
        )}
      >
        <div className="flex border-b border-line">
          {(['DIRECT', 'GROUP'] as const).map((kind) => (
            <button
              key={kind}
              onClick={() => setTab(kind)}
              className={cn(
                'flex-1 px-4 py-3 text-[13px] font-medium transition-colors duration-200',
                tab === kind ? 'bg-paper-dim text-ink' : 'text-ink-soft hover:text-ink'
              )}
            >
              {kind === 'DIRECT' ? 'Direct' : 'Groups'}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto">
          {conversations.loading && conversations.initial ? (
            <div className="flex flex-col gap-2 p-3">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-14" />
              ))}
            </div>
          ) : conversations.error ? (
            <p className="p-5 text-sm text-red-700">{conversations.error.message}</p>
          ) : list.length === 0 ? (
            <p className="p-6 text-sm leading-relaxed text-ink-soft">
              {tab === 'DIRECT'
                ? 'No conversations yet. They start when you or a client opens a chat from an application.'
                : 'No group chats yet.'}
            </p>
          ) : (
            list.map((conversation) => {
              const unread =
                unreadByConversation[conversation.conversation_id] ?? conversation.unread_count
              return (
                <button
                  key={conversation.conversation_id}
                  onClick={() => navigate(`/app/chats/${conversation.conversation_id}`)}
                  className={cn(
                    'flex w-full items-start gap-3 border-b border-line px-4 py-3.5 text-left transition-colors duration-200 hover:bg-paper-dim',
                    conversation.conversation_id === openId && 'bg-paper-dim'
                  )}
                >
                  <Avatar name={title(conversation)} size={36} />
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center justify-between gap-2">
                      <span className="truncate text-sm font-medium text-ink">
                        {title(conversation)}
                      </span>
                      {conversation.last_message_at && (
                        <span className="shrink-0 text-[10px] text-ink-soft">
                          {relativeDate(conversation.last_message_at)}
                        </span>
                      )}
                    </span>
                    <span className="mt-0.5 flex items-center justify-between gap-2">
                      <span className="truncate text-xs text-ink-soft">
                        {conversation.kind === 'GROUP'
                          ? `${conversation.member_names.length + 1} members`
                          : 'Direct message'}
                      </span>
                      {unread > 0 && (
                        <span className="shrink-0 rounded-full bg-student px-1.5 py-0.5 text-[10px] font-semibold text-white">
                          {unread}
                        </span>
                      )}
                    </span>
                  </span>
                </button>
              )
            })
          )}
        </div>
      </div>

      {/* Thread */}
      <div className={cn('min-w-0 flex-1 flex-col', openId ? 'flex' : 'hidden md:flex')}>
        {!openId ? (
          <div className="flex flex-1 items-center justify-center p-6">
            <EmptyState
              title="Select a conversation"
              body="Pick someone on the left, or start a chat from an applicant or a project you applied to."
            />
          </div>
        ) : (
          <>
            <div className="flex items-center gap-3 border-b border-line px-5 py-3.5">
              <button onClick={() => navigate('/app/chats')} className="md:hidden" aria-label="Back">
                <ArrowLeft size={18} />
              </button>
              <Avatar name={open ? title(open) : '?'} size={36} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-ink">{open ? title(open) : 'Chat'}</p>
                {open?.kind === 'GROUP' && (
                  <p className="flex items-center gap-1 text-[11px] text-ink-soft">
                    <Users size={11} /> {open.member_names.length + 1} members
                  </p>
                )}
              </div>
            </div>

            {open?.safety_warning && (
              <div className="flex items-start gap-2.5 border-b border-business bg-business-dim px-5 py-3">
                <AlertTriangle size={15} className="mt-0.5 shrink-0 text-business-ink" />
                <p className="text-xs leading-relaxed text-ink">{open.safety_warning}</p>
              </div>
            )}

            <div className="flex-1 space-y-3 overflow-y-auto bg-paper-dim/60 p-5">
              {thread.loading && thread.initial ? (
                <div className="flex flex-col gap-3">
                  {Array.from({ length: 4 }).map((_, i) => (
                    <Skeleton key={i} className={cn('h-12', i % 2 ? 'ml-auto w-1/2' : 'w-2/3')} />
                  ))}
                </div>
              ) : thread.error ? (
                <ErrorState message={thread.error.message} onRetry={thread.refetch} />
              ) : (
                <>
                  {thread.data?.next && (
                    <div className="flex justify-center">
                      <Button variant="ghost" size="sm" onClick={loadOlder}>
                        Load older messages
                      </Button>
                    </div>
                  )}

                  {messages.length === 0 && (
                    <p className="py-10 text-center text-sm text-ink-soft">
                      No messages yet. Say hello.
                    </p>
                  )}

                  {messages.map((message) => {
                    const mine = message.sender === session?.profile.id
                    return (
                      <div
                        key={message.id}
                        className={cn('flex', mine ? 'justify-end' : 'justify-start')}
                        style={{ animation: 'jz-rise 280ms cubic-bezier(0.22,1,0.36,1) both' }}
                      >
                        <div className="max-w-[78%]">
                          {open?.kind === 'GROUP' && !mine && message.sender_name && (
                            <Label className="mb-1">{message.sender_name}</Label>
                          )}
                          <div
                            className={cn(
                              'rounded-lg px-4 py-2.5 text-sm leading-relaxed',
                              mine
                                ? 'rounded-br-none bg-student text-white'
                                : 'rounded-bl-none border border-line bg-white text-ink',
                              message.risk_decision === 'WARN' && 'ring-2 ring-business'
                            )}
                          >
                            {message.body}
                            {message.has_attachment && (
                              <a
                                href={downloadUrl(`/api/messages/${message.id}/attachment/`)}
                                target="_blank"
                                rel="noreferrer"
                                className={cn(
                                  'mt-2 flex items-center gap-2 border px-2.5 py-1.5 text-xs transition-colors',
                                  mine
                                    ? 'border-white/30 hover:bg-white/10'
                                    : 'border-line hover:bg-paper-dim'
                                )}
                              >
                                <Download size={12} />
                                {message.attachment_name || 'Attachment'}
                              </a>
                            )}
                          </div>
                          <span
                            className={cn(
                              'mt-1 block text-[10px] text-ink-soft',
                              mine ? 'text-right' : 'text-left'
                            )}
                          >
                            {clockTime(message.created_at)}
                          </span>
                        </div>
                      </div>
                    )
                  })}
                </>
              )}
              <div ref={endRef} />
            </div>

            <div className="flex items-center gap-2 border-t border-line p-4">
              <input
                ref={fileRef}
                type="file"
                accept=".pdf,.jpg,.jpeg,.png,.webp"
                className="hidden"
                onChange={(event) => {
                  const file = event.target.files?.[0]
                  if (file) attach.run(file).catch(() => {})
                  event.target.value = ''
                }}
              />
              <button
                onClick={() => fileRef.current?.click()}
                disabled={attach.pending}
                aria-label="Attach a file"
                className="flex h-10 w-10 shrink-0 items-center justify-center border border-line text-ink-soft transition-colors hover:border-ink hover:text-ink disabled:opacity-50"
              >
                <Paperclip size={16} />
              </button>
              <input
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault()
                    send.run().catch(() => {})
                  }
                }}
                placeholder="Write a message"
                className={inputClass}
              />
              <button
                onClick={() => send.run().catch(() => {})}
                disabled={!draft.trim() || send.pending}
                aria-label="Send"
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-ink text-paper transition-transform duration-200 active:scale-95 disabled:opacity-40"
              >
                <Send size={16} />
              </button>
            </div>

            {(send.error || attach.error) && (
              <p className="border-t border-red-200 bg-red-50 px-4 py-2 text-xs text-red-800">
                {(send.error ?? attach.error)?.message}
              </p>
            )}
          </>
        )}
      </div>
    </div>
  )
}
