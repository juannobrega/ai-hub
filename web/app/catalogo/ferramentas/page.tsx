import { entityIcons } from "@/lib/entities";
import { PhasePlaceholder } from "@/components/ui/PhasePlaceholder";

export const metadata = { title: "Ferramentas" };

export default function Page() {
  return (
    <PhasePlaceholder
      title="Ferramentas"
      icon={entityIcons.tool}
      phase="F3"
      concept="Uma ferramenta é uma capacidade que o agente pode invocar: uma chamada HTTP, uma operação de OpenAPI, um servidor MCP ou outro agente. Ferramentas que escrevem em sistemas podem exigir aprovação humana antes de executar."
    />
  );
}
