"""Educational integer-only sorts; never aliases for Flashsort/learned sort."""

from .algorithms import recursive_distribution_sort


class ReferenceLimitError(ValueError):
    """The educational reference is outside its declared practical budget."""


def quick_sort(values):
    if len(values) > 20000:
        raise ReferenceLimitError("Educational quicksort guard: n > 20000")
    output, stack = [], [list(values)]
    while stack:
        part = stack.pop()
        if len(part) < 2:
            output.extend(part)
            continue
        pivot = part[len(part) // 2]
        below, equal, above = [], [], []
        for value in part:
            (below if value < pivot else above if value > pivot else equal).append(
                value
            )
        # Equal records form a terminal block, handled by the next traversal.
        if below or above:
            stack.extend([above, equal, below])
        else:
            output.extend(equal)
    return output


def merge_sort(values):
    source = list(values)
    width = 1
    while width < len(source):
        target = []
        for start in range(0, len(source), width * 2):
            left, right = (
                source[start : start + width],
                source[start + width : start + 2 * width],
            )
            i = j = 0
            while i < len(left) and j < len(right):
                if left[i] <= right[j]:
                    target.append(left[i])
                    i += 1
                else:
                    target.append(right[j])
                    j += 1
            target.extend(left[i:])
            target.extend(right[j:])
        source = target
        width *= 2
    return source


def radix_sort(values):
    if not values:
        return []
    lo = min(values)
    source = [value - lo for value in values]
    passes = (max(source).bit_length() + 7) // 8
    if passes > 64:
        raise ReferenceLimitError("Educational radix guard: more than 64 byte passes")
    for shift in range(0, passes * 8, 8):
        buckets = [[] for _ in range(256)]
        for value in source:
            buckets[(value >> shift) & 255].append(value)
        source = [value for bucket in buckets for value in bucket]
    return [value + lo for value in source]


REFERENCES = dict(
    quick_python=quick_sort,
    merge_python=merge_sort,
    radix_python=radix_sort,
    bucket_python=recursive_distribution_sort,
    sorted_builtin=sorted,
)
