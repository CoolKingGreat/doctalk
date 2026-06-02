import logging
import torch

logger = logging.getLogger(__name__)

if torch.backends.mps.is_available():
    DEVICE = "mps"
    N_GPU_LAYERS = -1
    logger.info("Metal (MPS) GPU available. Offloading models to GPU.")
elif torch.cuda.is_available():
    DEVICE = "cuda"
    N_GPU_LAYERS = -1
    logger.info("CUDA GPU available. Offloading models to GPU.")
else:
    DEVICE = "cpu"
    N_GPU_LAYERS = 0
    logger.info("No GPU detected. Running models on CPU.")
