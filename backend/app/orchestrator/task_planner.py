"""Task Planner — builds execution DAG from classified intents."""
import uuid
import json
from collections import defaultdict, deque
from typing import Any

# ---------------------------------------------------------------------------
# Sentinel / marker used internally when no dependency exists.
# ---------------------------------------------------------------------------
_ROOT_MARKER = "__root__"


class TaskPlanner:
    """Constructs, prioritises, and optimises a directed acyclic graph (DAG)
    of sub-tasks derived from a classified user intent.

    The planner is stateless — every public method is async and returns a
    fresh result.  Internal helpers are synchronous pure functions so they can
    be composed and tested independently.
    """

    MAX_DEPTH = 4
    MAX_TASKS = 5

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def build_dag(self, intent: dict, sub_intents: list[dict]) -> dict:
        """Build DAG of sub-tasks with dependency edges.

        Parameters
        ----------
        intent : dict
            The top-level classified intent (e.g. ``{"intent": "teaching", ...}``).
        sub_intents : list[dict]
            One dict per decomposed sub-task.  Each dict SHOULD include:
            - ``task``: str — human-readable task description
            - ``skills``: list[str] — required skills
            - ``depends_on``: list[int] — indices (0-based) of upstream sub_intents

        Returns
        -------
        dict
            ``{"dag_id": str, "nodes": [...], "edges": [...], "critical_path": [...]}``
        """
        dag_id = str(uuid.uuid4())

        # ---- 1. Create nodes -------------------------------------------------
        nodes: list[dict] = []
        for idx, si in enumerate(sub_intents):
            node = {
                "node_id": str(uuid.uuid4()),
                "task": si.get("task", {}),
                "description": si.get("description", si.get("task", "")),
                "intent": si.get("intent", intent.get("intent", "unknown")),
                "skills": si.get("skills", []),
                "assigned_agent": None,
                "priority": 3,
                "depends_on": [],  # will be resolved below
                "status": "pending",
                "_source_index": idx,  # transient — used for dependency resolution
            }
            nodes.append(node)

        # ---- 2. Resolve dependencies -----------------------------------------
        # Build a lookup from sub_intent index -> node_id.
        index_to_node_id: dict[int, str] = {
            n["_source_index"]: n["node_id"] for n in nodes
        }

        for node in nodes:
            source_idx = node["_source_index"]
            upstream_indices: list[int] = sub_intents[source_idx].get("depends_on", [])
            resolved: list[str] = []
            for up_idx in upstream_indices:
                nid = index_to_node_id.get(up_idx)
                if nid and nid != node["node_id"]:
                    resolved.append(nid)
            node["depends_on"] = resolved

        # ---- 3. Build edges --------------------------------------------------
        edges: list[dict] = []
        for node in nodes:
            for dep_id in node["depends_on"]:
                edges.append({"from": dep_id, "to": node["node_id"]})

        # ---- 4. Compute critical path ----------------------------------------
        critical_path = self._compute_critical_path(nodes, edges)

        # ---- 5. Enforce MAX_TASKS --------------------------------------------
        if len(nodes) > self.MAX_TASKS:
            nodes, edges = await self._merge_lowest_priority(nodes, edges)

        # ---- 6. Clean up transient fields ------------------------------------
        for node in nodes:
            node.pop("_source_index", None)

        return {
            "dag_id": dag_id,
            "nodes": nodes,
            "edges": edges,
            "critical_path": critical_path,
        }

    async def assign_priority(self, dag: dict) -> dict:
        """Assign priority (1-5) to each node based on dependency depth and urgency.

        Rules (applied in order)
        ------------------------
        1.  Compute depth of each node (distance from a root).
        2.  Base priority = min(5, depth + 2).  Deeper nodes must finish first
            so they get higher priority.
        3.  Teaching / scores intents → +1 priority boost.
        4.  Nodes with more downstream dependents → +1 priority boost.
        5.  Cap at 5, floor at 1.
        """
        nodes: list[dict] = dag.get("nodes", [])
        edges: list[dict] = dag.get("edges", [])

        if not nodes:
            return dag

        # ---- Compute depth ---------------------------------------------------
        depth = self._compute_depths(nodes, edges)

        # ---- Count dependents (out-degree) -----------------------------------
        dependent_count: dict[str, int] = defaultdict(int)
        for edge in edges:
            dependent_count[edge["from"]] += 1

        # ---- Apply scoring ---------------------------------------------------
        for node in nodes:
            nid = node["node_id"]
            d = depth.get(nid, 0)
            base = min(5, d + 2)

            intent = (node.get("intent") or "").lower()
            if intent in ("teaching", "scores"):
                base += 1

            if dependent_count.get(nid, 0) > 1:
                base += 1

            node["priority"] = max(1, min(5, base))

        dag["nodes"] = nodes
        return dag

    async def detect_parallelism(self, dag: dict) -> list[list[str]]:
        """Identify groups of tasks that can run in parallel.

        Two nodes may execute concurrently when:
        * Neither depends on the other (no path in either direction).
        * They share no common unfinished dependency — i.e. their transitive
          dependency sets are disjoint (they can be satisfied independently).

        Returns
        -------
        list[list[str]]
            Each inner list is a group of node_ids that can run together.
        """
        nodes: list[dict] = dag.get("nodes", [])
        edges: list[dict] = dag.get("edges", [])

        if len(nodes) <= 1:
            return [[n["node_id"] for n in nodes]] if nodes else []

        node_ids = [n["node_id"] for n in nodes]

        # ---- Build adjacency (directed) and reachability ---------------------
        adj: dict[str, set[str]] = {nid: set() for nid in node_ids}
        for edge in edges:
            adj[edge["from"]].add(edge["to"])

        # Transitive closure via Floyd-Warshall on the boolean matrix (small N).
        reachable: dict[str, set[str]] = {nid: set(adj[nid]) for nid in node_ids}
        # Expand reachability (up to MAX_TASKS = 5 nodes so O(N^3) is trivial).
        changed = True
        while changed:
            changed = False
            for nid in node_ids:
                current = reachable[nid].copy()
                for mid in list(current):
                    before = len(reachable[nid])
                    reachable[nid] |= reachable.get(mid, set())
                    if len(reachable[nid]) > before:
                        changed = True

        # ---- Transitive dependencies (all ancestors) -------------------------
        ancestors: dict[str, set[str]] = {nid: set() for nid in node_ids}
        for nid in node_ids:
            for other in node_ids:
                if nid in reachable.get(other, set()):
                    ancestors[nid].add(other)

        # ---- Greedy grouping (graph coloring on the complement) --------------
        def _independent(a: str, b: str) -> bool:
            """True when a and b can run in parallel."""
            if a in reachable.get(b, set()) or b in reachable.get(a, set()):
                return False
            # They must not share ancestors (common unfinished dependency).
            if ancestors.get(a, set()) & ancestors.get(b, set()):
                return False
            return True

        groups: list[list[str]] = []
        remaining: set[str] = set(node_ids)

        # Sort by depth descending so deeper nodes (which tend to gate others)
        # are assigned first, leaving more parallelism for the rest.
        depth = self._compute_depths(nodes, edges)
        sorted_ids = sorted(node_ids, key=lambda nid: depth.get(nid, 0), reverse=True)

        for nid in sorted_ids:
            if nid not in remaining:
                continue
            group = [nid]
            remaining.discard(nid)
            for other in sorted_ids:
                if other not in remaining:
                    continue
                if all(_independent(other, member) for member in group):
                    group.append(other)
                    remaining.discard(other)
            groups.append(group)

        return groups

    async def optimize_dag(self, dag: dict) -> dict:
        """Optimise the DAG for execution efficiency.

        Transformations
        ---------------
        1.  **Merge sequential single-dependency chains** — when node B is the
            sole dependent of node A and node B has no other incoming edges,
            they can be merged into one compound node.
        2.  **Remove redundant nodes** — nodes whose outputs are subsumed by
            another node (same intent + skills subset) are dropped, and edges
            are rewired.
        3.  Recompute the critical path after merging.
        """
        nodes: list[dict] = dag.get("nodes", [])
        edges: list[dict] = dag.get("edges", [])

        if len(nodes) <= 1:
            return dag

        node_map: dict[str, dict] = {n["node_id"]: n for n in nodes}

        # ---- Compute in-degree and out-degree --------------------------------
        in_deg: dict[str, int] = defaultdict(int)
        out_deg: dict[str, int] = defaultdict(int)
        children: dict[str, list[str]] = defaultdict(list)
        parents: dict[str, list[str]] = defaultdict(list)

        for edge in edges:
            in_deg[edge["to"]] += 1
            out_deg[edge["from"]] += 1
            children[edge["from"]].append(edge["to"])
            parents[edge["to"]].append(edge["from"])

        # ---- 1. Merge sequential chains --------------------------------------
        merged_set: set[str] = set()

        for nid, node in list(node_map.items()):
            if nid in merged_set:
                continue
            # Walk forward while each node has exactly 1 successor
            # and that successor has exactly 1 predecessor.
            chain = [nid]
            current = nid
            while True:
                succ = children.get(current, [])
                if len(succ) != 1:
                    break
                next_id = succ[0]
                if in_deg.get(next_id, 0) != 1:
                    break
                if next_id in merged_set:
                    break
                chain.append(next_id)
                current = next_id

            if len(chain) <= 1:
                continue

            # Merge chain[1:] into chain[0].
            anchor = node_map[chain[0]]
            for merged_nid in chain[1:]:
                merged_node = node_map[merged_nid]
                merged_set.add(merged_nid)
                # Combine skills (deduplicated).
                existing_skills = set(anchor.get("skills", []))
                for s in merged_node.get("skills", []):
                    existing_skills.add(s)
                anchor["skills"] = list(existing_skills)
                # Combine task descriptions.
                anchor_desc = anchor.get("description", "")
                merged_desc = merged_node.get("description", "")
                anchor["description"] = f"{anchor_desc} ; {merged_desc}" if merged_desc else anchor_desc
                # Inherit the merged node's children.
                anchor["depends_on"] = list({
                    d for d in anchor.get("depends_on", [])
                    if d not in merged_set
                })

        # Remove merged nodes.
        nodes = [n for n in nodes if n["node_id"] not in merged_set]

        # ---- 2. Remove redundant nodes ---------------------------------------
        # Two nodes are redundant when they have identical intent AND one's
        # skill set is a subset of the other's.
        redundant: set[str] = set()
        for i, a in enumerate(nodes):
            if a["node_id"] in redundant:
                continue
            for j, b in enumerate(nodes):
                if i >= j or b["node_id"] in redundant:
                    continue
                intent_a = (a.get("intent") or "").lower()
                intent_b = (b.get("intent") or "").lower()
                if intent_a != intent_b:
                    continue
                skills_a = set(a.get("skills", []))
                skills_b = set(b.get("skills", []))
                if skills_a.issubset(skills_b) and skills_b != skills_a:
                    redundant.add(a["node_id"])
                elif skills_b.issubset(skills_a) and skills_a != skills_b:
                    redundant.add(b["node_id"])

        if redundant:
            # Rewire: for each redundant node R, connect each parent of R to
            # each child of R; then drop R.
            for rid in redundant:
                for parent in parents.get(rid, []):
                    for child in children.get(rid, []):
                        if parent != child:
                            # Avoid duplicate edges.
                            children[parent].append(child)
                            parents[child].append(parent)
            nodes = [n for n in nodes if n["node_id"] not in redundant]

        # ---- 3. Rebuild edges ------------------------------------------------
        node_ids = {n["node_id"] for n in nodes}
        new_edges: list[dict] = []
        for edge in edges:
            frm = edge["from"]
            to = edge["to"]
            if frm in node_ids and to in node_ids:
                new_edges.append(edge)

        # Add any newly created edges from the redundant-node rewiring.
        seen_edges = {(e["from"], e["to"]) for e in new_edges}
        for nid in node_ids:
            for child_id in children.get(nid, []):
                if child_id in node_ids and (nid, child_id) not in seen_edges:
                    new_edges.append({"from": nid, "to": child_id})
                    seen_edges.add((nid, child_id))

        # ---- 4. Recompute critical path --------------------------------------
        critical_path = self._compute_critical_path(nodes, new_edges)

        dag["nodes"] = nodes
        dag["edges"] = new_edges
        dag["critical_path"] = critical_path
        return dag

    # ------------------------------------------------------------------
    # Internal helpers (pure functions)
    # ------------------------------------------------------------------

    def _compute_critical_path(
        self, nodes: list[dict], edges: list[dict]
    ) -> list[str]:
        """Compute the critical path through the DAG using the longest-path
        (forward/backward pass) algorithm.

        Returns the node_ids along *one* critical path.  When multiple paths
        share the same length the first one encountered (by topological order)
        is returned.
        """
        if not nodes:
            return []

        node_ids = {n["node_id"] for n in nodes}
        # Filter edges to only those whose endpoints both exist.
        valid_edges = [
            e for e in edges if e["from"] in node_ids and e["to"] in node_ids
        ]

        # ---- Build adjacency and in-degree -----------------------------------
        adj: dict[str, list[str]] = {nid: [] for nid in node_ids}
        in_deg: dict[str, int] = {nid: 0 for nid in node_ids}
        for edge in valid_edges:
            adj[edge["from"]].append(edge["to"])
            in_deg[edge["to"]] += 1

        # Topological order.
        topo = self._topological_sort(nodes, valid_edges)
        if not topo:
            # Fallback to insertion order if graph has a cycle.
            topo = [n["node_id"] for n in nodes]

        # ---- Forward pass: earliest start (unit weight per node) -------------
        est: dict[str, int] = {nid: 0 for nid in node_ids}
        for nid in topo:
            for child in adj[nid]:
                candidate = est[nid] + 1
                if candidate > est.get(child, 0):
                    est[child] = candidate

        # Find the maximum EST (sink node(s)).
        max_est = max(est.values()) if est else 0

        # ---- Backward pass: latest start -------------------------------------
        lst: dict[str, int] = {nid: max_est for nid in node_ids}
        for nid in reversed(topo):
            for child in adj[nid]:
                candidate = lst[child] - 1
                if candidate < lst[nid]:
                    lst[nid] = candidate

        # ---- Identify critical nodes (slack == 0) ----------------------------
        critical_nodes = {nid for nid in node_ids if est.get(nid, 0) == lst.get(nid, 0)}

        # ---- Walk one critical path from source to sink ----------------------
        # Find a source that is on the critical path (EST == 0).
        sources = [
            nid for nid in topo if in_deg.get(nid, 0) == 0 and nid in critical_nodes
        ]
        if not sources:
            # Fallback: pick any critical node with minimal EST.
            min_est_val = min(est.values())
            sources = [nid for nid in critical_nodes if est.get(nid, 0) == min_est_val]

        if not sources:
            return []

        # Greedy walk: at each step pick the critical child with the largest EST
        # (which equals LST on the critical path).
        path: list[str] = []
        visited: set[str] = set()
        current = sources[0]
        while current and current not in visited:
            visited.add(current)
            path.append(current)
            # Pick next critical child.
            candidates = [
                child
                for child in adj.get(current, [])
                if child in critical_nodes and child not in visited
            ]
            if not candidates:
                break
            current = max(candidates, key=lambda c: est.get(c, 0))

        return path

    def _topological_sort(
        self, nodes: list[dict], edges: list[dict]
    ) -> list[str]:
        """Return node_ids in topological order using Kahn's algorithm.

        Returns an empty list if the graph contains a cycle.
        """
        node_ids = [n["node_id"] for n in nodes]
        if not node_ids:
            return []

        # Build in-degree map.
        in_deg: dict[str, int] = {nid: 0 for nid in node_ids}
        adj: dict[str, list[str]] = {nid: [] for nid in node_ids}

        for edge in edges:
            frm, to = edge["from"], edge["to"]
            if frm in in_deg and to in in_deg:
                adj[frm].append(to)
                in_deg[to] += 1

        # Kahn's algorithm.
        queue: deque[str] = deque(
            nid for nid in node_ids if in_deg.get(nid, 0) == 0
        )
        result: list[str] = []

        while queue:
            nid = queue.popleft()
            result.append(nid)
            for child in adj.get(nid, []):
                in_deg[child] -= 1
                if in_deg[child] == 0:
                    queue.append(child)

        return result if len(result) == len(node_ids) else []

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _compute_depths(
        self, nodes: list[dict], edges: list[dict]
    ) -> dict[str, int]:
        """Compute the depth of every node (longest path from any root)."""
        node_ids = [n["node_id"] for n in nodes]
        if not node_ids:
            return {}

        # Build reverse adjacency (child -> parents).
        parents: dict[str, list[str]] = {nid: [] for nid in node_ids}
        for edge in edges:
            to = edge["to"]
            if to in parents:
                parents[to].append(edge["from"])

        depth: dict[str, int] = {}
        topo = self._topological_sort(nodes, edges)
        if not topo:
            topo = node_ids

        for nid in topo:
            parent_depths = [depth.get(p, -1) for p in parents.get(nid, [])]
            depth[nid] = (max(parent_depths) + 1) if parent_depths else 0

        return depth

    async def _merge_lowest_priority(
        self, nodes: list[dict], edges: list[dict]
    ) -> tuple[list[dict], list[dict]]:
        """Reduce the node count to MAX_TASKS by merging the lowest-priority
        leaf node into its single parent, repeating until the limit is met.

        Always tries to merge a leaf with in-degree == 1 so the merge is
        structurally simple.  If no such leaf exists, merges any leaf.
        """
        if len(nodes) <= self.MAX_TASKS:
            return nodes, edges

        # Build lookup structures.
        node_map: dict[str, dict] = {n["node_id"]: n for n in nodes}
        children: dict[str, list[str]] = defaultdict(list)
        parents: dict[str, list[str]] = defaultdict(list)

        for edge in edges:
            children[edge["from"]].append(edge["to"])
            parents[edge["to"]].append(edge["from"])

        in_deg: dict[str, int] = {
            n["node_id"]: len(parents.get(n["node_id"], [])) for n in nodes
        }

        while len(nodes) > self.MAX_TASKS:
            # Find leaves (out-degree == 0).
            leaves = [
                n
                for n in nodes
                if len(children.get(n["node_id"], [])) == 0
            ]
            if not leaves:
                # No leaves: break cycles by removing an arbitrary node.
                nodes.pop()
                continue

            # Prefer leaves with a single parent and low priority.
            leaves.sort(key=lambda n: (
                0 if len(parents.get(n["node_id"], [])) == 1 else 1,
                n.get("priority", 3),
            ))

            target = leaves[0]
            target_id = target["node_id"]
            target_parents = parents.get(target_id, [])

            if target_parents:
                # Merge into the first parent.
                parent_id = target_parents[0]
                parent_node = node_map.get(parent_id)
                if parent_node:
                    # Absorb skills.
                    existing = set(parent_node.get("skills", []))
                    for s in target.get("skills", []):
                        existing.add(s)
                    parent_node["skills"] = list(existing)
                    # Absorb description.
                    p_desc = parent_node.get("description", "")
                    t_desc = target.get("description", "")
                    if t_desc:
                        parent_node["description"] = f"{p_desc} ; {t_desc}"
                    # Rewire: connect parent to target's children.
                    for child_id in children.get(target_id, []):
                        children[parent_id].append(child_id)
                        parents[child_id] = [
                            p if p != target_id else parent_id
                            for p in parents.get(child_id, [])
                        ]

            # Remove target.
            nodes = [n for n in nodes if n["node_id"] != target_id]
            # Clean up children / parents maps.
            children.pop(target_id, None)
            parents.pop(target_id, None)
            for ch_list in children.values():
                if target_id in ch_list:
                    ch_list.remove(target_id)

        # Rebuild edges.
        node_ids = {n["node_id"] for n in nodes}
        new_edges: list[dict] = []
        seen = set()
        for nid, ch_list in children.items():
            if nid not in node_ids:
                continue
            for ch in ch_list:
                if ch in node_ids and (nid, ch) not in seen:
                    new_edges.append({"from": nid, "to": ch})
                    seen.add((nid, ch))

        return nodes, new_edges
