import requests
from prefect import task

from create_tiles.alignment_graph import place_images
from create_tiles.config import SERVICE_ESTIMATE_URL, STORAGE_URL
from create_tiles.tasks.capture_g import capture
from create_tiles.tasks.estimate_g import register_estimated_coords
from create_tiles.utils import game_tile_to_screen_lefttop_coord, parse_xy_str


def can_overlap(params, first, second):
    a = game_tile_to_screen_lefttop_coord(params, *first)
    b = game_tile_to_screen_lefttop_coord(params, *second)
    return (
        abs(a[0] - b[0]) < params.capture.image_width
        and abs(a[1] - b[1]) < params.capture.image_height
    )


def match_pair(params, first, second, captures, session):
    ax, ay = game_tile_to_screen_lefttop_coord(params, *first)
    bx, by = game_tile_to_screen_lefttop_coord(params, *second)
    payload = {
        'reference_path': captures[first]['path'],
        'target_path': captures[second]['path'],
        'hint_x': bx - ax,
        'hint_y': by - ay,
        'max_shift_x': params.capture.margin_width * 2,
        'max_shift_y': params.capture.margin_height * 2,
    }
    response = session.post(f'{SERVICE_ESTIMATE_URL}/match', json=payload, timeout=180)
    response.raise_for_status()
    results = response.json()['matches']
    if not results:
        print(f"No verified screenshot match: {first} -> {second}", flush=True)
    return [(first, second, result['x'], result['y']) for result in results]


def verify_pair(first, second, dx, dy, captures, session):
    payload = {
        'reference_path': captures[first]['path'],
        'target_path': captures[second]['path'],
        'x': dx,
        'y': dy,
    }
    response = session.post(f'{SERVICE_ESTIMATE_URL}/verify', json=payload, timeout=180)
    response.raise_for_status()
    result = response.json()['matches']
    if not isinstance(result, bool):
        raise ValueError(f"Expected overlapping screenshots: {first}, {second}")
    return result


def capture_dict(capture_results):
    captures = {}
    for group in capture_results:
        for key, value in group.items():
            captures[parse_xy_str(key)] = value
    return captures


def clear_derived_tiles(map_id, session):
    for category in ('rawtiles', 'tiles'):
        url = f'{STORAGE_URL}/images/{category}/{map_id}/'
        response = session.delete(url, timeout=30)
        if response.status_code != 404:
            response.raise_for_status()


@task(tags=['all', 'estimate'], retries=5, retry_delay_seconds=20)
def match_group(params, pairs, capture_results):
    captures = capture_dict(capture_results)
    with requests.Session() as session:
        return [
            edge for first, second in pairs
            for edge in match_pair(params, first, second, captures, session)
        ]


def bridge_candidates(first, second, existing, params):
    candidates = []
    radius = max(1, params.delta // 4)
    offsets = [(0, 0), (1, 0), (0, 1), (-1, 0), (0, -1)]
    offsets.extend(
        (dx * distance, dy * distance)
        for distance in (radius, radius * 2)
        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))
    )
    for numerator in (1, 2, 3):
        x = (first[0] * (4 - numerator) + second[0] * numerator) // 4
        y = (first[1] * (4 - numerator) + second[1] * numerator) // 4
        for offset_x, offset_y in offsets:
            candidate = (x + offset_x, y + offset_y)
            if (
                0 <= candidate[0] < params.map_size.x
                and 0 <= candidate[1] < params.map_size.y
                and candidate not in existing
                and candidate not in candidates
            ):
                candidates.append(candidate)
    return candidates


def solve_alignment(params, captures, edges, session, capture_extra):
    original_nodes = set(captures)
    if not original_nodes:
        raise ValueError("No screenshots available for alignment")
    anchor = (0, 0)
    if anchor not in original_nodes:
        raise ValueError("Alignment requires the (0, 0) anchor screenshot")

    start = min(original_nodes, key=lambda node: (
        (node[0] * 2 - params.map_size.x + 1) ** 2
        + (node[1] * 2 - params.map_size.y + 1) ** 2,
        node,
    ))
    max_extra = max(4, len(original_nodes) * 4)
    attempted = set(captures)
    for attempt in range(max_extra + 1):
        hints = {
            node: game_tile_to_screen_lefttop_coord(params, *node)
            for node in captures
        }
        positions, conflict = place_images(
            captures, edges, hints,
            (params.capture.image_width, params.capture.image_height),
            lambda first, second, dx, dy: verify_pair(
                first, second, dx, dy, captures, session
            ),
            max_attempts=max(1000, len(captures) * 128),
            start=start,
        )
        if positions is not None:
            return {
                f'x{x}_y{y}': {
                    'x': positions[(x, y)][0],
                    'y': positions[(x, y)][1],
                }
                for x, y in original_nodes
            }

        if attempt == max_extra:
            break
        first, second = sorted(conflict)
        candidates = bridge_candidates(first, second, attempted, params)
        if not candidates:
            raise ValueError(f"Unable to resolve screenshot alignment between {first} and {second}")
        extra = candidates[0]
        attempted.add(extra)
        print(f"Capturing alignment bridge {extra} between {first} and {second}", flush=True)
        path = f'/images/screenshots/{params.map_id}/alignment_x{extra[0]}_y{extra[1]}.png'
        capture_extra(params=params, x=extra[0], y=extra[1], output_path=path, session=session)
        trial_captures = {**captures, extra: {'path': path}}
        new_edges = []
        for node in sorted(captures):
            if not can_overlap(params, node, extra):
                continue
            new_edges.extend(match_pair(params, node, extra, trial_captures, session))
        if not new_edges:
            for node in sorted(captures):
                if not can_overlap(params, node, extra):
                    continue
                ax, ay = game_tile_to_screen_lefttop_coord(params, *node)
                bx, by = game_tile_to_screen_lefttop_coord(params, *extra)
                if verify_pair(node, extra, bx - ax, by - ay, trial_captures, session):
                    new_edges.append((node, extra, bx - ax, by - ay))
                    break
        if new_edges:
            captures[extra] = trial_captures[extra]
            edges.extend(new_edges)

    raise ValueError(f"Screenshot alignment unresolved after {max_extra} additional captures")


@task(tags=['all', 'estimate', 'capture'])
def align_all(params, capture_results, edge_results):
    captures = capture_dict(capture_results)
    edges = [
        (tuple(first), tuple(second), dx, dy)
        for group in edge_results for first, second, dx, dy in group
    ]
    with requests.Session() as session:
        result = solve_alignment(params, captures, edges, session, capture)
        for key, coords in result.items():
            screenshot_id = captures[parse_xy_str(key)]['screenshot_id']
            register_estimated_coords(screenshot_id, coords['x'], coords['y'], session)
    return result
