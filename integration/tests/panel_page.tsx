"use client";
// Only for integration/tests/check_panel.py: the panel of the verifier page alone, because the whole page needs the login of the team.
import MlAnalysisPanel from "@/components/verifier/MlAnalysisPanel";

const IDS = ["none", "running", "failed", "low", "high", "linked", "offline"];

export default function Page() {
  return (
    <main className="mx-auto max-w-3xl p-6">
      {IDS.map((id) => (
        <div key={id} data-testid={id}>
          <MlAnalysisPanel
            campaignId={id}
            token="test"
            titleOf={(other) =>
              other === "1-honest" ? "Dialysis for Rafiqul" : undefined
            }
          />
        </div>
      ))}
    </main>
  );
}
