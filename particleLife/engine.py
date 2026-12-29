"""Particle life physics. Depends on NumPy only."""
import numpy as np
try: 
    from forces_gpu import compute_accel
except: 
    from forces import compute_accel
import math, time

class Engine:
    def __init__(self, parent = None, n_types=5, seed=None):
        self.parent = parent
        self.n_types = n_types
        self.rng = np.random.default_rng(seed)
        self.reset()

    def randomize_matrix(self):
        # matrix[i, j]: how strongly type i is drawn to type j (-1 to 1)
        self.parent.matrix = self.rng.uniform(-1, 1, (self.n_types, self.n_types))

    def reset(self):
        self.positions = self.rng.random((self.parent.initialPop, 2))
        self.velocities = np.zeros(( self.parent.initialPop, 2))
        self.types = self.rng.integers(0, self.n_types, self.parent.initialPop)

    def density(self, bins=80, sigma=0.02):
        """Smoothed density per type, shape (n_types, bins, bins), indexed [t, x, y].
        A value of 1 means the average density of that type.
        """
        k = np.fft.fftfreq(bins, d=1 / bins)  # whole cycles across the world
        blur = np.exp(-2 * (np.pi * sigma) ** 2 * (k[:, None] ** 2 + k[None, :] ** 2))
        result = np.zeros((self.n_types, bins, bins))
        for t in range(self.n_types):
            pos = self.positions[self.types == t]
            if len(pos) == 0:
                continue
            grid, _, _ = np.histogram2d(pos[:, 0], pos[:, 1], bins=bins,
                                        range=[[0, 1], [0, 1]])
            smooth = np.fft.ifft2(np.fft.fft2(grid) * blur).real  # wraps at edges
            result[t] = smooth * bins ** 2 / len(pos)
        return result

    def stepOld(self, dt=0.02):
        # delta[i, j] points from particle i to particle j, wrapping at the edges
        t1 = time.perf_counter()
        
        delta = self.positions[None, :, :] - self.positions[:, None, :]
        delta -= np.round(delta)
        dist = np.sqrt((delta ** 2).sum(axis=2))
        r = dist / self.parent.interactionRange

        attraction = self.parent.matrix[self.types[:, None], self.types[None, :]]
        near = r / self.parent.beta - 1
        far = attraction * (1 - np.abs(2 * r - 1 - self.parent.beta) / (1 - self.parent.beta))
        strength = np.where(r < self.parent.beta, near, np.where(r < 1, far, 0.0))
        np.fill_diagonal(strength, 0.0)

        direction = delta / np.maximum(dist, 1e-9)[:, :, None]
        if not self.parent.numba:
            accel = (direction * strength[:, :, None]).sum(axis=1)
            accel *= self.parent.interactionRange * self.parent.force
        else: 
            radius = 0.12 * math.sqrt(1200 / self.parent.initialPop)
            t0 = time.perf_counter()
            accel = compute_accel(self.positions, self.types, self.parent.matrix,
                                  self.parent.interactionRange, self.parent.beta)
            print(len(self.positions), self.parent.interactionRange, time.perf_counter() - t0)
            accel *= self.parent.interactionRange * self.parent.force
        
        self.velocities *= np.exp(-self.parent.friction * dt)
        self.velocities += accel * dt
        self.positions = (self.positions + self.velocities * dt) % 1.0
        print( "total step time", len(self.positions), self.parent.interactionRange, time.perf_counter() - t1)

    def step(self, dt=0.02):
        p = self.parent
        if p.numba:
            accel = compute_accel(self.positions, self.types, p.matrix,
                                  p.interactionRange, p.beta)
        else:
            delta = self.positions[None, :, :] - self.positions[:, None, :]
            delta -= np.round(delta)
            dist = np.sqrt((delta ** 2).sum(axis=2))
            r = dist / p.interactionRange
            attraction = p.matrix[self.types[:, None], self.types[None, :]]
            near = r / p.beta - 1
            far = attraction * (1 - np.abs(2 * r - 1 - p.beta) / (1 - p.beta))
            strength = np.where(r < p.beta, near, np.where(r < 1, far, 0.0))
            np.fill_diagonal(strength, 0.0)
            direction = delta / np.maximum(dist, 1e-9)[:, :, None]
            accel = (direction * strength[:, :, None]).sum(axis=1)

        accel *= p.interactionRange * p.force
        self.velocities *= np.exp(-p.friction * dt)
        self.velocities += accel * dt
        self.positions = (self.positions + self.velocities * dt) % 1.0
