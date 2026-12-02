import { entityIcons } from "@/lib/entities";
import { PhasePlaceholder } from "@/components/ui/PhasePlaceholder";

export const metadata = { title: "Agentes" };

export default function Page() {
  return (
    <PhasePlaceholder
      title="Agentes"
      icon={entityIcons.agent}
      phase="F1"
      concept="Um agente é uma configuração executável: prompt de sistema, modelo primário com fallbacks opcionais, ferramentas, bases de conhecimento e tetos de execução. Cada alteração cria uma versão imutável, e publicar é um ato explícito."
    />
  );
}
