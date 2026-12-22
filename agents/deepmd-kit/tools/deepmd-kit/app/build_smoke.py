from deepmd.pt.cxx_op import ENABLE_CUSTOMIZED_OP

from scientific import cpu_model_smoke

if __name__ == "__main__":
    if not ENABLE_CUSTOMIZED_OP:
        raise RuntimeError("DeePMD custom native ops were not built/loaded")
    cpu_model_smoke()
    print("DeePMD native PyTorch ops and se_e2_a CPU energy/force model available")
