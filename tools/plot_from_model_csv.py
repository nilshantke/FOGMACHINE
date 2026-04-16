import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy.stats import norm

# load CSV with model parameters
df = pd.read_csv("tools/plots/per_row/00000_models_manifest_bicycle_gmm_5d10ce87_run_39.csv")

# evaluation grid
x = np.linspace(0, 86400, 2000)  # one day in seconds, adjust as needed
pdf = np.zeros_like(x)

# sum Gaussian components
for _, row in df.iterrows():
    w, mu, var = row["weight"], row["mean"], row["variance"]
    pdf += w * norm.pdf(x, loc=mu, scale=np.sqrt(var))

# plot
plt.figure(figsize=(9,5))
plt.plot(x/3600, pdf, label=f"{df.obj_type.iloc[0]} (run {df.run_idx.iloc[0]})")
plt.xlabel("Hours")
plt.ylabel("Probability density")
plt.title("Reconstructed PDF from exported GMM CSV")
plt.grid(True, ls="--", alpha=0.5)
plt.legend()
plt.tight_layout()
plt.show()
