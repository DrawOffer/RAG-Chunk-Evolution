import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import ReviewWorkbench from "./ReviewWorkbench";
import CoverageExplorer from "./CoverageExplorer";
import StudyOverview from "./StudyOverview";
import SupplementEntry from "./SupplementEntry";
import type { Packet } from "./lib/contracts";
import "./styles.css";
function App() {
  const [packet, setPacket] = useState<Packet | null>(null),
    [error, setError] = useState("");
  useEffect(() => {
    fetch(new URL("packet.json", new URL(".", location.href)), { cache: "no-store" })
      .then(async (r) => {
        if (!r.ok) throw new Error("材料服务暂不可用");
        const data = await r.json();
        if (
          !["human_review_packet_v1", "human_review_packet_v2"].includes(data.schema) ||
          !Array.isArray(data.tasks) ||
          !Array.isArray(data.records)
        )
          throw new Error("材料格式不正确");
        setPacket(data);
      })
      .catch((e) => setError(e.message));
  }, []);
  return packet ? (
    <ReviewWorkbench packet={packet} />
  ) : (
    <main className="startup">
      <h1>文档核对台</h1>
      <p>{error || "正在载入本地材料…"}</p>
      {error && <button onClick={() => location.reload()}>重新载入</button>}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(
  location.pathname.startsWith("/supplement/") ? <SupplementEntry /> :
  new URLSearchParams(location.search).get("view") === "study" ? <StudyOverview /> :
  new URLSearchParams(location.search).get("view") === "coverage" ? <CoverageExplorer /> : <App />
);
