# Demo script (about 90 seconds)

Record against the offline server, after `CITO_OFFLINE=1 uv run cito rebuild`.

1. Start on the landing page. Read the headline: "Find the facts that cite themselves." Say that cito times a Wikipedia phrase against the sources later attached to it, and that the strongest result is "loop suspected", not proof.
2. Point at the Coati preview, which is loaded from `GET /api/traces/coati`, and at the command `cito trace Coati "Brazilian aardvark"`.
3. Open the Coati trace. The verdict strip says loop suspected. Name the computed counts that are on screen. Say the unsourced add is revision 225140818 on 2008-07-12, and the sentence has no ref.
4. On the swimlane, follow the orange dashed edge: the Bucks Free Press article dated 2013-02-20 is cited by a later Wikipedia revision. Say the New Yorker piece is green because the fetched page debunks the nickname. Nodes without a date sit in the undated gutter.
5. Hover one node so the provenance (URL, method, confidence) is visible. Toggle "View as table".
6. Open the suite. Show Coati and Triboulet as loop suspected, Maurice Jarre as inconclusive, Alan MacMasters as clean because the live title is the hoax article, and the three controls as clean. Say `make test` reruns this offline from `data/cache` and `cases/`.
