from collections import defaultdict


def place_images(nodes, edges, hints, image_size, compatible, max_attempts, start=(0, 0)):
    """Choose image positions whose overlapping pixels agree with every placed image."""
    nodes = set(nodes)
    origin = (0, 0)
    if origin not in nodes:
        raise ValueError("Alignment requires the (0, 0) anchor screenshot")
    if start not in nodes:
        raise ValueError(f"Unknown starting screenshot: {start}")

    width, height = image_size
    relations = defaultdict(dict)
    for source, target, dx, dy in edges:
        if source not in nodes or target not in nodes:
            raise ValueError(f"Unknown alignment node: {source}, {target}")
        relations[source].setdefault(target, set()).add((dx, dy))
        relations[target].setdefault(source, set()).add((-dx, -dy))

    nearby = defaultdict(set)
    ordered = sorted(nodes)
    for index, first in enumerate(ordered):
        ax, ay = hints[first]
        for second in ordered[index + 1:]:
            bx, by = hints[second]
            if abs(ax - bx) < width and abs(ay - by) < height:
                nearby[first].add(second)
                nearby[second].add(first)

    positions = {start: (0, 0)}
    checks = {}
    attempts = 0
    last_conflict = None
    conflict_depth = -1
    stack = []
    choose_node = True

    def candidates_for(node):
        hx, hy = hints[node]
        anchor_x, anchor_y = hints[start]
        candidates = {(hx - anchor_x, hy - anchor_y)}
        for other in nearby[node] & positions.keys():
            ox, oy = positions[other]
            ohx, ohy = hints[other]
            candidates.add((ox + hx - ohx, oy + hy - ohy))
            if node in relations[other]:
                for dx, dy in relations[other][node]:
                    candidates.add((ox + dx, oy + dy))
        return sorted(
            candidates,
            key=lambda p: (
                abs(p[0] - hx + anchor_x),
                -sum(
                    (p[0] - positions[other][0], p[1] - positions[other][1])
                    in relations[other].get(node, ())
                    for other in nearby[node] & positions.keys()
                ),
                abs(p[1] - hy + anchor_y),
                p,
            ),
        )

    def fits(node, position):
        nonlocal last_conflict, conflict_depth
        x, y = position
        connected = False
        for other, (ox, oy) in positions.items():
            dx, dy = x - ox, y - oy
            if abs(dx) >= width or abs(dy) >= height:
                continue
            if width - abs(dx) >= min(64, width) and height - abs(dy) >= min(64, height):
                connected = True
            if (dx, dy) in relations[other].get(node, ()):
                continue
            key = (other, node, dx, dy)
            if key not in checks:
                checks[key] = compatible(other, node, dx, dy)
            if not checks[key]:
                if len(positions) > conflict_depth:
                    last_conflict = (other, node)
                    conflict_depth = len(positions)
                return False, other
        if not connected:
            other = min(positions, key=lambda n: (
                (hints[n][0] - hints[node][0]) ** 2
                + (hints[n][1] - hints[node][1]) ** 2
            ))
            if len(positions) > conflict_depth:
                last_conflict = (other, node)
                conflict_depth = len(positions)
            return False, other
        return True, None

    while True:
        if len(positions) == len(nodes):
            origin_x, origin_y = positions[origin]
            return {
                node: (x - origin_x, y - origin_y)
                for node, (x, y) in positions.items()
            }, None
        if choose_node:
            remaining = nodes - positions.keys()
            node = min(
                remaining,
                key=lambda n: (
                    -len(relations[n].keys() & positions.keys()),
                    -len(nearby[n] & positions.keys()),
                    -len(relations[n]),
                    n,
                ),
            )
            stack.append([node, candidates_for(node), 0, set(nearby[node] & positions.keys())])
            choose_node = False

        node, candidates, index, dependencies = stack[-1]
        positions.pop(node, None)
        if index == len(candidates):
            stack.pop()
            # Only a candidate source or a blocking image can change this result.
            while stack and stack[-1][0] not in dependencies:
                skipped = stack.pop()
                positions.pop(skipped[0], None)
            if not stack:
                return None, last_conflict
            dependencies.discard(stack[-1][0])
            stack[-1][3].update(dependencies)
            continue
        stack[-1][2] += 1
        attempts += 1
        if attempts > max_attempts:
            print(f"Screenshot alignment search exceeded {max_attempts} candidate placements", flush=True)
            return None, last_conflict or (start, node)
        valid, blocking_node = fits(node, candidates[index])
        if valid:
            positions[node] = candidates[index]
            choose_node = True
        else:
            dependencies.add(blocking_node)
