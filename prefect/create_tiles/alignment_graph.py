from collections import defaultdict, deque


def align_components(nodes, edges):
    """Resolve relative integer translations and report inconsistent cycles."""
    nodes = set(nodes)
    adjacency = defaultdict(list)
    for source, target, dx, dy in edges:
        if source not in nodes or target not in nodes:
            raise ValueError(f"Unknown alignment node: {source}, {target}")
        adjacency[source].append((target, dx, dy))
        adjacency[target].append((source, -dx, -dy))

    positions = {}
    components = []
    conflicts = set()
    for root in sorted(nodes):
        if root in positions:
            continue
        positions[root] = (0, 0)
        queue = deque([root])
        component = set()
        while queue:
            source = queue.popleft()
            component.add(source)
            sx, sy = positions[source]
            for target, dx, dy in adjacency[source]:
                expected = (sx + dx, sy + dy)
                if target not in positions:
                    positions[target] = expected
                    queue.append(target)
                elif positions[target] != expected:
                    conflicts.add(tuple(sorted((source, target))))
        components.append(component)
    return positions, components, sorted(conflicts)


def discard_disproved_edges(nodes, edges):
    """Discard a conflicting edge only when independent triangles disprove it."""
    edges = list(edges)
    while True:
        _, components, conflicts = align_components(nodes, edges)
        if not conflicts:
            return edges

        relations = defaultdict(dict)
        for source, target, dx, dy in edges:
            if target in relations[source]:
                raise ValueError(f"Duplicate alignment edge: {source}, {target}")
            relations[source][target] = (dx, dy)
            relations[target][source] = (-dx, -dy)

        candidates = []
        for index, (source, target, dx, dy) in enumerate(edges):
            support = 0
            disagreement = 0
            for witness in relations[source].keys() & relations[target].keys():
                aw = relations[source][witness]
                wb = relations[witness][target]
                if (aw[0] + wb[0], aw[1] + wb[1]) == (dx, dy):
                    support += 1
                else:
                    disagreement += 1
            if support or disagreement < 2:
                continue
            trial = edges[:index] + edges[index + 1:]
            _, trial_components, trial_conflicts = align_components(nodes, trial)
            if len(trial_components) == len(components) and len(trial_conflicts) < len(conflicts):
                candidates.append((len(trial_conflicts), index))

        if not candidates:
            return edges
        candidates.sort()
        if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
            return edges
        index = candidates[0][1]
        print(f"Discarding disproved screenshot match: {edges[index]}", flush=True)
        del edges[index]


def essential_bridges(nodes, edges, original_nodes):
    """Find links whose removal disconnects original screenshots."""
    adjacency = defaultdict(set)
    for source, target, _, _ in edges:
        adjacency[source].add(target)
        adjacency[target].add(source)

    discovery = {}
    low = {}
    parent = {}
    original_count = {}
    bridges = []
    clock = 0
    for root in sorted(nodes):
        if root in discovery:
            continue
        discovery[root] = low[root] = clock
        original_count[root] = int(root in original_nodes)
        clock += 1
        stack = [(root, iter(adjacency[root]))]
        while stack:
            node, neighbors = stack[-1]
            try:
                neighbor = next(neighbors)
            except StopIteration:
                stack.pop()
                if node in parent:
                    previous = parent[node]
                    if (low[node] > discovery[previous] and
                            0 < original_count[node] < len(original_nodes)):
                        bridges.append(tuple(sorted((previous, node))))
                    low[previous] = min(low[previous], low[node])
                    original_count[previous] += original_count[node]
                continue
            if neighbor == parent.get(node):
                continue
            if neighbor not in discovery:
                parent[neighbor] = node
                discovery[neighbor] = low[neighbor] = clock
                original_count[neighbor] = int(neighbor in original_nodes)
                clock += 1
                stack.append((neighbor, iter(adjacency[neighbor])))
            else:
                low[node] = min(low[node], discovery[neighbor])

    return sorted(bridges)
