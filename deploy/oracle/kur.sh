#!/usr/bin/env bash
# Kariyerizin · Ubuntu sunucuda (Oracle Cloud Always Free) kurulum ve güncelleme.
#
# İlk kurulum (sunucuda, ubuntu kullanıcısıyla):
#   curl -fsSL https://raw.githubusercontent.com/Beyzadezandes/cv-uygulama/main/deploy/oracle/kur.sh | bash
# Güncelleme (aynı komut ya da):
#   bash /opt/kariyerizin/deploy/oracle/kur.sh
#
# Betik: Docker'ı kurar, güvenlik duvarında 80/443'ü açar, kodu /opt/kariyerizin'e çeker,
# ilk çalışmada .env oluşturur (APP_SECRET_KEY rastgele) ve uygulamayı başlatır.
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/Beyzadezandes/cv-uygulama.git}"
BRANCH="${BRANCH:-main}"
APP_DIR="${APP_DIR:-/opt/kariyerizin}"
DEPLOY_DIR="$APP_DIR/deploy/oracle"

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$*"; }

# 1) Docker
if ! command -v docker >/dev/null 2>&1; then
  say "Docker kuruluyor"
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl git
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER" || true
fi
DOCKER="docker"
if ! docker info >/dev/null 2>&1; then DOCKER="sudo docker"; fi

# 2) Güvenlik duvarı: Oracle'ın Ubuntu imajında iptables 22 dışındaki portları reddeder.
#    Google Cloud gibi engel kuralı olmayan sunucularda bu adım atlanır (bulut güvenlik
#    duvarı kuralı yeterli).
if command -v iptables >/dev/null 2>&1 && sudo iptables -S INPUT | grep -qE -- '-j (REJECT|DROP)'; then
  for port in 80 443; do
    if ! sudo iptables -C INPUT -p tcp --dport "$port" -j ACCEPT 2>/dev/null; then
      say "Güvenlik duvarında $port açılıyor"
      sudo iptables -I INPUT 1 -p tcp --dport "$port" -j ACCEPT
    fi
  done
  if ! sudo iptables -C INPUT -p udp --dport 443 -j ACCEPT 2>/dev/null; then
    sudo iptables -I INPUT 1 -p udp --dport 443 -j ACCEPT
  fi
  if command -v netfilter-persistent >/dev/null 2>&1; then
    sudo netfilter-persistent save >/dev/null
  else
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y iptables-persistent >/dev/null
    sudo netfilter-persistent save >/dev/null
  fi
fi

# 3) Kod
if [ -d "$APP_DIR/.git" ]; then
  say "Kod güncelleniyor"
  git -C "$APP_DIR" fetch --quiet origin "$BRANCH"
  git -C "$APP_DIR" reset --quiet --hard "origin/$BRANCH"
else
  say "Kod indiriliyor: $APP_DIR"
  sudo mkdir -p "$APP_DIR"
  sudo chown "$USER":"$USER" "$APP_DIR"
  git clone --quiet --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
fi

# 4) .env (yalnızca ilk kez)
cd "$DEPLOY_DIR"
if [ ! -f .env ]; then
  say ".env oluşturuluyor (APP_SECRET_KEY rastgele üretildi)"
  cp env.example .env
  secret="$(openssl rand -hex 32)"
  sed -i "s/^APP_SECRET_KEY=.*/APP_SECRET_KEY=$secret/" .env
  chmod 600 .env
  echo "Dil modeli ve Google/LinkedIn anahtarlarını eklemek için: nano $DEPLOY_DIR/.env"
fi

# 5) Başlat / güncelle
say "Uygulama derleniyor ve başlatılıyor (ilk seferde birkaç dakika sürer)"
$DOCKER compose up -d --build
$DOCKER image prune -f >/dev/null || true

say "Durum"
$DOCKER compose ps
domain="$(grep -E '^DOMAIN=' .env | cut -d= -f2-)"
echo
echo "Site: https://$domain  (DNS bu sunucuyu gösterdikten sonra sertifika kendiliğinden alınır)"
echo "İlk yönetici kurulum kodu için:  $DOCKER compose -f $DEPLOY_DIR/docker-compose.yml logs app | grep -i 'KURULUM KODU'"
