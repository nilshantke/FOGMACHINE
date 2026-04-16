from des4sg.simulation_config import SimulationConfig
import tools.verify_distributions as vd
from pathlib import Path
from des4sg.visualizer import Visualizer, Renderer
from PIL import Image
import matplotlib.pyplot as plt

if __name__ == "__main__":
    # 1. Set global DPI (Makes everything sharper)
    plt.rcParams['figure.dpi'] = 300 

    renderer = Renderer(
            results_path=Path('results/bruchsal/run_00'), 
            config_path=Path('configs/bruchsal'), 
            bbox=(1300, 1300), 
            focus_node_id="8e70ce02-d82b-44e2-9692-1b7e5327fe11"
        )

    # Load the state manually (render_at_timestamp usually does this internally)
    timestamp = 0
    system_state = renderer.state_loader.load_at_timestamp(timestamp)

    # 2. Call render_system_state directly and use size=2 or size=3
    # size=2 means: The image is physically created twice as large (20x20 inches instead of 10x10)
    print("📸 Rendering high-res frame...")
    img = renderer.render_system_state(system_state, size=2, timestamp=timestamp)
    
    # Save
    Image.fromarray(img).save("high_res_output.png")
    print("✅ High-res image saved!")
