import { useEffect } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { session } from '../api/client'
import { ChatView } from '../chat/ChatView'

/**
 * `/a/{nome}` — o chat do agente (ADR-0029).
 *
 * Fica fora do `AppLayout`: a conversa ocupa a tela inteira, como num chat
 * dedicado, e tem a própria barra de conversas. O link é o que se compartilha
 * com quem só quer usar o agente, não operar o Hub.
 *
 * Ainda exige sessão — o agente pertence a um workspace e o histórico é do
 * usuário. Sem sessão, manda para o login.
 */
export function AgentChatPage() {
  const { urlPath } = useParams<{ urlPath: string }>()
  const navigate = useNavigate()

  useEffect(() => {
    session.onLost(() => navigate('/entrar', { replace: true }))
    return () => session.onLost(null)
  }, [navigate])

  if (!urlPath) return null
  return (
    <div style={{ height: '100dvh', overflow: 'hidden' }}>
      <ChatView key={urlPath} urlPath={urlPath} />
    </div>
  )
}
