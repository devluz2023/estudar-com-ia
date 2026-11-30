from pathlib import Path
import re
import torch
import torch.nn as nn
from torchvision.utils import save_image

if torch.cuda.is_available():
    device = "cuda"
elif torch.backends.mps.is_available():
    device = "mps"
else:
    device = "cpu"


class Generator(nn.Module):
    def __init__(self, latent_dim: int, img_dim: int, channels: int, img_size: int):
        super().__init__()
        self.channels = channels
        self.img_size = img_size
        self.net = nn.Sequential(
            nn.Linear(latent_dim, 256),
            nn.LeakyReLU(0.2),
            nn.Linear(256, 512),
            nn.LeakyReLU(0.2),
            nn.Linear(512, 1024),
            nn.LeakyReLU(0.2),
            nn.Linear(1024, img_dim),
            nn.Tanh(),
        )

    def forward(self, z):
        return self.net(z).view(-1, self.channels, self.img_size, self.img_size)


def main():
    checkpoint_path = Path("modelo_gerador.pt")
    if not checkpoint_path.exists():
        print("Arquivo modelo_gerador.pt não encontrado. Treine o modelo antes.")
        return

    checkpoint = torch.load(checkpoint_path, map_location=device)
    latent_dim = checkpoint["latent_dim"]
    img_size = checkpoint["img_size"]
    channels = checkpoint["channels"]
    img_dim = channels * img_size * img_size

    G = Generator(latent_dim, img_dim, channels, img_size).to(device)
    G.load_state_dict(checkpoint["generator_state_dict"])
    G.eval()

    prompt_usuario = input("Qual imagem você quer gerar? ").strip() or "imagem"

    # Gera uma semente determinística a partir do texto digitado (opcional)
    seed = sum(ord(c) * (idx + 1) for idx, c in enumerate(prompt_usuario)) % (2**31)
    rng = torch.Generator(device=device).manual_seed(seed)

    with torch.no_grad():
        z = torch.randn(16, latent_dim, generator=rng, device=device)
        samples = (G(z) + 1) / 2

    nome_seguro = re.sub(r"[^a-zA-Z0-9_-]+", "_", prompt_usuario.lower()).strip("_") or "imagem"
    saida = f"{nome_seguro}.png"
    save_image(samples, saida, nrow=4)
    print(f"Imagem gerada e salva em: {saida}")


if __name__ == "__main__":
    main()