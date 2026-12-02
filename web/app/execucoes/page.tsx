import { entityIcons } from "@/lib/entities";
import { PhasePlaceholder } from "@/components/ui/PhasePlaceholder";

export const metadata = { title: "Execuções" };

export default function Page() {
  return (
    <PhasePlaceholder
      title="Execuções"
      icon={entityIcons.run}
      phase="F1"
      concept="Toda execução de agente, workflow, rotina, ingestão ou avaliação gera um run com spans aninhados — uma chamada de LLM, uma ferramenta, um retrieval — cada um com duração, tokens e custo. O inspetor mostra o prompt exato enviado ao provedor."
    />
  );
}
