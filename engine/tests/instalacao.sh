#!/bin/sh
# Instalação recém-feita, sem chave nenhuma: abre, grava, desenha uma prévia da marca e sobrevive a um reinício.
# Cria uma empresa de teste: não rode numa instalação em uso.
set -eu
U=http://localhost:5195
wait_up() { for _ in $(seq 60); do curl -fs "$U/api/rows/companies" >/dev/null 2>&1 && return; sleep 1; done; echo "não abriu"; exit 1; }
call() { curl -fsS -H 'Content-Type: application/json' -d "$2" "$U/api/call/$1"; }

wait_up
curl -fs "$U/" | grep -q 'OSLO. Social'
[ "$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: outro.com' "$U/")" = 403 ]
docker compose port app 5195 | grep -q '^127.0.0.1:'
ID=$(call create_company '{"company_name":"Empresa de teste"}' | tr -d '"')
call act "{\"company\":\"$ID\",\"action\":\"preview_brand\",\"args\":{}}" >/dev/null
for _ in $(seq 60); do
  JOB=$(curl -fs "$U/api/rows/jobs?_order=id&_limit=1")
  case $JOB in *'"done"'*) break ;; *'"failed"'*) echo "$JOB"; exit 1 ;; esac
  sleep 1
done
FILE=$(echo "$JOB" | grep -o "$ID/[^\"]*jpg" | head -1)
curl -fs "$U/api/files/posts/$FILE" | head -c 3 | od -An -tx1 | grep -q 'ff d8 ff'
docker compose restart
sleep 2
wait_up
curl -fs "$U/api/rows/companies" | grep -q "$ID"

# cópia de segurança e restauração, com os comandos do README
call set_connection "{\"company\":\"$ID\",\"provider\":\"pexels\",\"secret\":\"chave-de-teste\"}" >/dev/null
docker compose exec -T banco pg_dump -U postgres -Fc -f /tmp/banco.dump postgres
docker compose cp banco:/tmp/banco.dump ./banco.dump
docker compose cp app:/data ./copia-arquivos
docker compose down --volumes
docker compose up -d
wait_up
docker compose stop app
docker compose cp ./banco.dump banco:/tmp/banco.dump
docker compose exec -T banco pg_restore -U postgres -d postgres --clean --if-exists /tmp/banco.dump
docker compose run --rm --no-deps -u root -v ./copia-arquivos:/copia app sh -c "cp -a /copia/. /data/ && chown -R social /data"
docker compose up -d
wait_up
curl -fs "$U/api/files/posts/$FILE" | head -c 3 | od -An -tx1 | grep -q 'ff d8 ff'
# a chave guardada continua abrindo: a conferência chega ao Pexels, que recusa a de teste
call check_connection "{\"company\":\"$ID\",\"provider\":\"pexels\"}" >/dev/null
for _ in $(seq 40); do curl -fs "$U/api/rows/connections" | grep -q 'Pexels' && break; sleep 1; done
curl -fs "$U/api/rows/connections" | grep -q 'O Pexels recusou a chave'
echo "TUDO OK: instalação"
