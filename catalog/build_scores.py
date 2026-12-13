"""Builds data/scores.f64 and data/neutral.f64 (4,000 statements x 23 scores) from data/score_passes.json.

scores.f64   mean of the three scoring passes
neutral.f64  artificial catalog of Online Resource 1, Section S3: a linear transformation of the scores after which
             the statements, as unit vectors, vary equally in all 23 directions
"""
import json, os
import numpy as np

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
passes = json.load(open(os.path.join(DATA, 'score_passes.json')))['passes']
scores = np.array([passes[k] for k in 'ABC'], float).mean(0)
scores.astype('<f8').tofile(os.path.join(DATA, 'scores.f64'))

unit = lambda x: x / np.linalg.norm(x, axis=1)[:, None]
z = scores - scores.mean(0)
for _ in range(3000):   # fixed point: zero mean and equal variance after scaling to unit length
    w = 1 / np.linalg.norm(z, axis=1)
    z = z - (z * w[:, None]).sum(0) / w.sum()
    x = unit(z)
    eigenvalues, eigenvectors = np.linalg.eigh(x.T @ x / len(x))
    z = z @ eigenvectors @ np.diag(eigenvalues ** -.5) @ eigenvectors.T
    z /= np.linalg.norm(z, axis=1).mean()
unit(z).astype('<f8').tofile(os.path.join(DATA, 'neutral.f64'))
