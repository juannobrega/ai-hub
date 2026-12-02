import { entityIcons } from "@/lib/entities";
import { PhasePlaceholder } from "@/components/ui/PhasePlaceholder";

export const metadata = { title: "Bases de conhecimento" };

export default function Page() {
  return (
    <PhasePlaceholder
      title="Bases de conhecimento"
      icon={entityIcons.knowledgeBase}
      phase="F2"
      concept="Uma base de conhecimento é uma coleção de documentos indexada para busca semântica. As fontes são ingeridas, fragmentadas em chunks e indexadas no Weaviate, e cada resposta do agente cita o trecho exato que a sustenta."
    />
  );
}
