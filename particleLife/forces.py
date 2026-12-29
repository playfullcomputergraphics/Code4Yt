"""Fast particle life forces: Numba plus a uniform grid, in a wrapping 1 x 1 world.

Only particles in the same or neighboring grid cells are compared.
"""
import numpy as np
from numba import njit, prange

@njit(cache=True)
def _build_grid(positions, n_cells):
    """Linked list per cell: head[cell] -> particle, nxt[particle] -> next one."""
    head = np.full(n_cells * n_cells, -1)
    nxt = np.empty(len(positions), np.int64)
    for i in range(len(positions)):
        cx = int(positions[i, 0] * n_cells) % n_cells
        cy = int(positions[i, 1] * n_cells) % n_cells
        cell = cx * n_cells + cy
        nxt[i] = head[cell]
        head[cell] = i
    return head, nxt


@njit(parallel=True, fastmath=True, cache=True)
def compute_accel(positions, types, matrix, radius, beta):
    """Summed force vectors, shape (n, 2), before scaling by radius and force."""
    n = len(positions)
    accel = np.zeros((n, 2))
    n_cells = max(1, int(1.0 / radius))  # cells are at least `radius` wide
    if n_cells < 3:
        n_cells = 1  # too few cells for a grid: compare everything once
    head, nxt = _build_grid(positions, n_cells)
    reach = 1 if n_cells > 1 else 0

    for i in prange(n):
        x, y = positions[i, 0], positions[i, 1]
        cx = int(x * n_cells) % n_cells
        cy = int(y * n_cells) % n_cells
        ax = ay = 0.0
        for ox in range(-reach, reach + 1):
            for oy in range(-reach, reach + 1):
                j = head[((cx + ox) % n_cells) * n_cells + (cy + oy) % n_cells]
                while j >= 0:
                    if j != i:
                        dx = positions[j, 0] - x
                        dy = positions[j, 1] - y
                        dx -= np.rint(dx)  # shortest way around the edges
                        dy -= np.rint(dy)
                        d2 = dx * dx + dy * dy
                        if 0.0 < d2 < radius * radius:
                            d = np.sqrt(d2)
                            r = d / radius
                            if r < beta:
                                s = r / beta - 1.0
                            else:
                                s = matrix[types[i], types[j]] * (
                                    1.0 - abs(2.0 * r - 1.0 - beta) / (1.0 - beta))
                            ax += s * dx / d
                            ay += s * dy / d
                    j = nxt[j]
        accel[i, 0] = ax
        accel[i, 1] = ay
    return accel
