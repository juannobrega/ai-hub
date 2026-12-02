import { TooltipProvider } from './ui/Tooltip'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Navigate, Route, BrowserRouter as Router, Routes } from 'react-router-dom'
import { ApiError } from './api/client'
import { LoginPage } from './auth/LoginPage'
import { ToastProvider } from './components/Toast'
import { KnowledgeIcon, RoutineIcon, RunIcon, ToolIcon, WorkflowIcon } from './layout/icons'
import { AppLayout } from './layout/AppLayout'
import { AgentChatPage } from './pages/AgentChatPage'
import { AgentDetailPage } from './pages/AgentDetailPage'
import { AgentsPage } from './pages/AgentsPage'
import { CreateAgentPage } from './pages/CreateAgentPage'
import { CredentialsPage } from './pages/CredentialsPage'
import { HomePage } from './pages/HomePage'
import { MonitoringPage } from './pages/MonitoringPage'
import { PhasePage } from './pages/PhasePage'
import { ProvidersPage } from './pages/ProvidersPage'
import { TeamsPage } from './pages/TeamsPage'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // 401, 403 e 404 não melhoram com repetição.
      retry: (count, error) =>
        !(error instanceof ApiError && [401, 403, 404].includes(error.status)) && count < 2,
    },
  },
})

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delayDuration={320} skipDelayDuration={160}>
        <ToastProvider>
          <Router>
            <Routes>
              <Route path="/entrar" element={<LoginPage />} />
              <Route path="/a/:urlPath" element={<AgentChatPage />} />
              <Route element={<AppLayout />}>
                <Route index element={<HomePage />} />
                <Route path="/agentes" element={<AgentsPage />} />
                <Route path="/agentes/novo" element={<CreateAgentPage />} />
                <Route path="/agentes/:slug" element={<AgentDetailPage />} />
                <Route
                  path="/bases"
                  element={
                    <PhasePage
                      title="Bases de conhecimento"
                      icon={<KnowledgeIcon width={28} height={28} />}
                      phase="F2"
                      concept="Uma base é uma coleção de documentos indexada para busca semântica. As fontes são ingeridas, fragmentadas em chunks e indexadas no Weaviate, e cada resposta cita o trecho exato que a sustenta."
                    />
                  }
                />
                <Route
                  path="/ferramentas"
                  element={
                    <PhasePage
                      title="Ferramentas"
                      icon={<ToolIcon width={28} height={28} />}
                      phase="F3"
                      concept="Uma ferramenta é uma capacidade que o agente pode invocar: uma chamada HTTP, uma operação de OpenAPI, um servidor MCP ou outro agente. As que escrevem em sistemas podem exigir aprovação humana antes de executar."
                    />
                  }
                />
                <Route
                  path="/workflows"
                  element={
                    <PhasePage
                      title="Workflows"
                      icon={<WorkflowIcon width={28} height={28} />}
                      phase="F4"
                      concept="Um workflow compõe agentes com topologia explícita — sequência, supervisor com especialistas, ou grafo com condições e paralelismo. O estado é persistido em checkpoints, de modo que a execução pausa para aprovação humana e retoma depois."
                    />
                  }
                />
                <Route
                  path="/rotinas"
                  element={
                    <PhasePage
                      title="Rotinas"
                      icon={<RoutineIcon width={28} height={28} />}
                      phase="F5"
                      concept="Uma rotina une um alvo (agente ou workflow), um gatilho (cron, webhook ou evento) e uma política com retry, timeout e controle de concorrência. É como o Hub trabalha sem ninguém pedir."
                    />
                  }
                />
                <Route
                  path="/execucoes"
                  element={
                    <PhasePage
                      title="Execuções"
                      icon={<RunIcon width={28} height={28} />}
                      phase="F1"
                      concept="Toda execução gera um run com spans aninhados — chamada de LLM, ferramenta, retrieval — cada um com duração, tokens e custo. O inspetor mostra o prompt exato enviado ao provedor, e as tentativas de fallback aparecem como spans próprios."
                    />
                  }
                />
                <Route path="/monitoramento" element={<MonitoringPage />} />
                <Route path="/config/provedores" element={<ProvidersPage />} />
                <Route path="/config/credenciais" element={<CredentialsPage />} />
                <Route path="/config/times" element={<TeamsPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Router>
        </ToastProvider>
      </TooltipProvider>
    </QueryClientProvider>
  )
}
