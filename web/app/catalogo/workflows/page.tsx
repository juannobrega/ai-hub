import { entityIcons } from "@/lib/entities";
import { PhasePlaceholder } from "@/components/ui/PhasePlaceholder";

export const metadata = { title: "Workflows" };

export default function Page() {
  return (
    <PhasePlaceholder
      title="Workflows"
      icon={entityIcons.workflow}
      phase="F4"
      concept="Um workflow compõe agentes com topologia explícita — sequência, supervisor com especialistas ou grafo com condições e paralelismo. O estado é persistido em checkpoints, de modo que a execução pausa para aprovação humana e retoma depois."
    />
  );
}
