"""Trace-free Python port of the user-provided Inflection Sort V5 algorithm.

Source revision and adaptation boundary: inflection-source.json. This is a
same-language reference port, not a runtime claim about the original JS demo.
"""


def inflection_v5(values):
    a = list(values)
    if any(type(value) is not int for value in a):
        raise TypeError("Inflection Python reference requires exact integer keys")
    runs = []
    start = 0
    while start < len(a):
        end = start + 1
        direction = -1 if end < len(a) and a[end] < a[start] else 1
        while end < len(a) and (
            a[end] < a[end - 1] if direction == -1 else a[end] >= a[end - 1]
        ):
            end += 1
        runs.append((start, end, direction))
        start = end
    if len(runs) < 2:
        if runs and runs[0][2] == -1:
            a.reverse()
        return a
    cursors = [start if direction == 1 else end - 1 for start, end, direction in runs]
    size = 1
    while size < len(runs):
        size *= 2
    tree = [-1] * (size * 2)

    def valid(i):
        return i >= 0 and runs[i][0] <= cursors[i] < runs[i][1]

    def winner(i, j):
        if not valid(i):
            return j if valid(j) else -1
        if not valid(j):
            return i
        return i if a[cursors[i]] <= a[cursors[j]] else j

    for i in range(len(runs)):
        tree[size + i] = i
    for i in range(size - 1, 0, -1):
        tree[i] = winner(tree[2 * i], tree[2 * i + 1])
    output = []
    while tree[1] >= 0:
        chosen = tree[1]
        output.append(a[cursors[chosen]])
        cursors[chosen] += runs[chosen][2]
        node = size + chosen
        tree[node] = chosen if valid(chosen) else -1
        node //= 2
        while node:
            tree[node] = winner(tree[2 * node], tree[2 * node + 1])
            node //= 2
    # Retain the upstream output + copy-back path rather than optimizing it away.
    for i, value in enumerate(output):
        a[i] = value
    return a


INFLECTION_REFERENCES = {"inflection_v5_python_port": inflection_v5}
