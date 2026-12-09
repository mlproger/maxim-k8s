# Assistant

[![ci](https://github.com/mlproger/maxim-k8s/actions/workflows/ci.yml/badge.svg?branch=lab-6)](https://github.com/mlproger/maxim-k8s/actions/workflows/ci.yml?query=branch%3Alab-6)

Персональный ассистент на FastAPI. Репозиторий ведётся в рамках лабораторных по Docker и Kubernetes.

Автор: Федченко Максим, ИСУ 467857

## Как запустить

```bash
docker build -t fedchenko-assistant:v1 .
docker run -d \
  --name fedchenko-assistant-1 \
  -p 5487:5487 \
  -e APP_OWNER=fedchenko \
  -e APP_SECRET=secret57fedchenko \
  fedchenko-assistant:v1
```

## Переменные окружения

| Переменная | Для чего | Пример |
| --- | --- | --- |
| `APP_OWNER` | ваша фамилия, показывается на главной и в `/me` | `fedchenko` |
| `APP_SECRET` | секретный ключ для эндпоинта `/secret/{key}` | `secret57fedchenko` |
| `PORT` | порт приложения (задан в Dockerfile) | `5487` |

## Как проверить

```bash
curl http://localhost:5487/health
curl http://localhost:5487/me
curl http://localhost:5487/secret/secret57fedchenko
```

## Docker: сборка и оптимизация образа (ЛР №2)

В каталоге два Dockerfile:

- `Dockerfile` - базовая версия (Этап 1 лабораторной).
- `Dockerfile.optimized` - multi-stage сборка с `pip install --no-cache-dir`, установкой `curl` и `HEALTHCHECK` (Этапы 2 и 4).

```bash
# Базовый образ
docker build -t fedchenko-assistant:v1 .

# Оптимизированный образ
docker build -t fedchenko-assistant:v2 -f Dockerfile.optimized .

# Финальная версия с healthcheck
docker build -t fedchenko-assistant:final -f Dockerfile.optimized .
docker tag fedchenko-assistant:final fedchenko-assistant:1.0.0

# Статус healthcheck
docker ps --filter "name=fedchenko-assistant" --format "table {{.Names}}\t{{.Status}}"
```

`.dockerignore` исключает из контекста сборки `__pycache__/`, кеши, `.git`, логи и сами Dockerfile/README, чтобы образ не раздувался и не тащил лишние/чувствительные файлы.

## Хранение данных (ЛР №3)

PostgreSQL 15 хранит заметки в базе `fedchenko57`. Именованный volume
`fedchenko-pgdata` монтируется в `/var/lib/postgresql/data` и используется при
пересоздании PostgreSQL. Ассистент слушает порт `8057`. При заданной
`DATABASE_URL` он создаёт таблицу `notes` при первом запуске. Запрос `/health`
проверяет доступность таблицы. Запуски из ЛР №2 без `DATABASE_URL` хранят заметки
в памяти процесса.

Команды ниже выполняются из `solutions/assist-py`. Этапы запускаются по порядку.
Порты хоста `5487` и `8057` должны быть свободны.

| Команда | Что выполняется |
| --- | --- |
| `bash lab3.sh 1` | Создаёт volume, запускает `fedchenko-postgres` с публикацией `5487:5432`, собирает `fedchenko-assistant:v3` и запускает `fedchenko-assistant` с публикацией `8057:8057`. Ассистент подключается к `host.docker.internal:5487`. Выводит ответы четырёх HTTP-запросов. |
| `bash lab3.sh 2` | Пересоздаёт ассистента, проверяет изменение ID контейнера и сохранение первой заметки. Выводит время и логин с именем хоста. |
| `bash lab3.sh 3` | Запускает `fedchenko-assistant-config` с привязкой `config:/app/config:ro` и выводит конфигурацию из контейнера. |
| `bash lab3.sh 4` | Пересоздаёт оба контейнера в сети `fedchenko-backend` с прежним volume. Ассистент подключается к `fedchenko-postgres:5432` через Docker DNS. У PostgreSQL больше нет опубликованного порта. Проверяет HTTP и ping снаружи и изнутри сети. |
| `bash lab3.sh 5` | Выводит контейнеры, volume и сеть вместе с временем, логином и хостом. |

Чтобы проверить обновление привязанного файла на этапе 3, измените на хосте
`maintenance_mode=false` на `maintenance_mode=true` в `config/app.conf` и
выполните:

```bash
docker restart fedchenko-assistant-config
docker exec fedchenko-assistant-config cat /app/config/app.conf
```

После демонстрации верните исходное значение в файле. Параметры файла служат для
проверки bind mount. Учебные учётные данные передаются в контейнеры через
переменные окружения.

## Docker Compose (ЛР №4)

Стек состоит из FastAPI-приложения `app`, PostgreSQL 15 (`db`) и Redis 7
(`redis`). Все сервисы подключены к сети `fedchenko-backend`; данные БД
хранятся в томе `fedchenko-pgdata`. Приложение запускается после успешных
healthcheck базы и Redis. Погода кэшируется на 120 секунд; `/cache/stats`
показывает число и названия кэшированных городов.

Из `solutions/assist-py` запустите:

```bash
cp .env.example .env
# Заполните APP_SECRET и POSTGRES_PASSWORD в .env.
docker compose up -d --build
docker compose ps
curl http://localhost:8057/health
curl http://localhost:8057/weather/Moscow
curl http://localhost:8057/weather/Moscow
curl http://localhost:8057/cache/stats
```

Порты хоста: PostgreSQL `5487`, Redis `6427`, приложение `8057`. Файл `.env`
исключён из Git; `.env.example` содержит только шаблон. Для масштабирования:

```bash
docker compose down
docker compose -f docker-compose.scale.yml up -d --build --scale app=3
docker compose -f docker-compose.scale.yml ps
docker compose -f docker-compose.scale.yml port --index 1 app 8057
docker compose -f docker-compose.scale.yml port --index 2 app 8057
docker compose -f docker-compose.scale.yml port --index 3 app 8057
docker compose -f docker-compose.scale.yml down
docker compose up -d
```

В конфигурации масштабирования Docker назначает каждому экземпляру отдельный
порт хоста. Все экземпляры используют один Redis-кэш.

Сохраните скриншоты терминала в `solutions/reports/lab-3/` под именами
`step-01-curl.png`, `step-02-persistence.png`, `step-03-config.png`,
`step-04-ping-outside.png`, `step-04-ping-inside.png` и
`step-05-infrastructure.png`. В каталоге отчёта дважды выполните
`pdflatex -no-shell-escape -halt-on-error main.tex` и сохраните готовый
`main.pdf` как `ЛР3_Федченко_МВ_467857.pdf`.

## Kubernetes (ЛР №5)

Тот же стек описан манифестами в каталоге `k8s/`. Вместо Docker Compose
ресурсами управляет кластер: Deployment держит реплики, Service даёт стабильное
имя, ConfigMap и Secret передают конфигурацию, PersistentVolumeClaim хранит
данные PostgreSQL.

| Файл | Ресурс | Зачем |
| --- | --- | --- |
| `app-configmap.yaml` | ConfigMap `fedchenko-app-config` | несекретные переменные: `APP_OWNER`, `POSTGRES_USER`, `POSTGRES_DB`, `REDIS_URL`, `CACHE_TTL` |
| `app-secret.example.yaml` | Secret `fedchenko-app-secret` (шаблон) | `APP_SECRET` и `POSTGRES_PASSWORD` |
| `postgres-pvc.yaml` | PVC `fedchenko-postgres-pvc` | 1Gi под данные БД |
| `postgres-deployment.yaml` | Deployment `fedchenko-postgres` | PostgreSQL 15 на этом PVC |
| `postgres-service.yaml` | Service `fedchenko-postgres` | имя `fedchenko-postgres:5432` внутри кластера |
| `redis-deployment.yaml` | Deployment `fedchenko-redis` | Redis 7, кэш без тома |
| `redis-service.yaml` | Service `fedchenko-redis` | имя `fedchenko-redis:6379` |
| `app-deployment.yaml` | Deployment `fedchenko-app` | 2 реплики FastAPI, init-контейнер ждёт БД и кэш, readiness и liveness пробы |
| `app-service.yaml` | Service `fedchenko-app` (NodePort) | доступ с хоста |
| `app-ingress.yaml` | Ingress `fedchenko-app-ingress` | бонус: хост `fedchenko.local` |

### Порядок применения

Commands run from `solutions/assist-py`. Порядок важен: Secret и ConfigMap
должны существовать раньше подов, PVC раньше PostgreSQL.

```bash
minikube start --driver=docker --cpus=2 --memory=4096
docker build -t fedchenko-assistant:v5 .
minikube image load fedchenko-assistant:v5

cp k8s/app-secret.example.yaml k8s/app-secret.yaml
# Для настоящего кластера замените POSTGRES_PASSWORD и APP_SECRET.

kubectl apply -f k8s/app-secret.yaml
kubectl apply -f k8s/app-configmap.yaml
kubectl apply -f k8s/postgres-pvc.yaml
kubectl apply -f k8s/postgres-deployment.yaml
kubectl apply -f k8s/postgres-service.yaml
kubectl apply -f k8s/redis-deployment.yaml
kubectl apply -f k8s/redis-service.yaml
kubectl apply -f k8s/app-deployment.yaml
kubectl apply -f k8s/app-service.yaml
```

После первого применения каталог целиком обновляется одной командой
`kubectl apply -f k8s/`. Настоящий `k8s/app-secret.yaml` исключён из Git, в
репозитории лежит только шаблон `app-secret.example.yaml`.

### Как проверить

```bash
kubectl get pods -o wide          # все поды Running, READY 1/1
kubectl get pvc                  # fedchenko-postgres-pvc в статусе Bound
kubectl get svc                  # у fedchenko-app тип NodePort
kubectl port-forward svc/fedchenko-app 8080:5487
```

Во втором терминале:

```bash
curl http://127.0.0.1:8080/                # hostname = имя пода, server_time
curl http://127.0.0.1:8080/health          # database connected, redis true
curl http://127.0.0.1:8080/weather/Moscow  # source api
curl http://127.0.0.1:8080/weather/Moscow  # source cache
curl http://127.0.0.1:8080/cache/stats
curl -X POST http://127.0.0.1:8080/notes \
  -H "Content-Type: application/json" -d '{"text":"Заметка из Kubernetes"}'
curl http://127.0.0.1:8080/notes
kubectl describe pod <pod-name>            # Ready True, Readiness и Liveness
```

На Windows с драйвером `docker` команда `kubectl port-forward` работает без
открытого туннеля, а `minikube service fedchenko-app` открывает туннель и держит
терминал занятым.

### Ingress

```bash
minikube addons enable ingress
kubectl apply -f k8s/app-ingress.yaml
kubectl get ingress
```

Доступ к `http://fedchenko.local` настраивается через `minikube tunnel` и запись
в `hosts`; без туннеля запрос проверяется так:

```bash
kubectl port-forward -n ingress-nginx svc/ingress-nginx-controller 8081:80
curl -H "Host: fedchenko.local" http://127.0.0.1:8081/health
```

Readiness показывает, готов ли под принимать трафик: пока проба не проходит, под
исключён из Service. Liveness сообщает, что контейнер жив, и при провале kubelet
перезапускает контейнер. Поэтому в `app-deployment.yaml` readiness срабатывает
раньше (5 с), а liveness позже (15 с) и реже (20 с).

Скриншоты для отчёта снимаются скриптом `../reports/lab-5/capture_evidence.py`:

```bash
cd ../reports/lab-5
kubectl port-forward svc/fedchenko-app 8080:5487 &
kubectl port-forward -n ingress-nginx svc/ingress-nginx-controller 8081:80 &
python capture_evidence.py
```

Скрипт выполняет `kubectl` и `curl`, складывает вывод в `step-*.txt` и рисует по
нему `step-*.png`. В каталоге отчёта дважды выполните
`pdflatex -no-shell-escape -halt-on-error main.tex` и сохраните готовый PDF как
`ЛР5_Федченко_МВ_467857.pdf`.

## CI/CD и кластер (ЛР №6)

Ветка `lab-6` собирает образ в GitHub Actions после проверки Python-кода и
публикует его в GHCR для `linux/amd64` и `linux/arm64`. Образ для кластера
закрепляется тегом `sha-<короткий SHA>` из успешного запуска Actions.

Схема: `fedchenko-master` (k3s server, метка `role=db`, PostgreSQL с
`local-path` PVC) ↔ `fedchenko-worker` (k3s agent, метка `role=app`).
Итоговый стенд: master на Mac Максима, worker на Mac Романа; оба Mac были
подключены к одному Wi-Fi. Выводы предварительного стенда из двух ВМ на одном
Mac отделены в `solutions/reports/lab-6/evidence/local-rehearsal/`.
Четыре реплики приложения распределяются между узлами через
`topologySpreadConstraints`; Redis доступен обоим узлам внутри кластера.
NodePort приложения — `30057`, внутренний порт — `5487`.

На master после подключения worker и назначения меток примените манифесты из
`solutions/assist-py/`. Сначала создайте локальный `k8s/app-secret.yaml` из
шаблона и задайте свои учебные значения. Файл исключён из Git. Применяйте
файлы по порядку, показанному в разделе ЛР №5; `app-deployment.yaml` должен
содержать SHA образа из успешного CI. Для проверки используйте
`kubectl get nodes -o wide`, `kubectl get pods -o wide` и запросы на
`http://<IP_узла>:30057/` с обеих машин.

Новая версия: измените видимый текст приложения, запушьте коммит в `lab-6`,
дождитесь зелёного CI и выполните
`kubectl set image deployment/fedchenko-app app=ghcr.io/mlproger/maxim-k8s:sha-<новый_SHA>`.
Проверьте `kubectl rollout status deployment/fedchenko-app` и ответ `GET /`.
Для отката выполните `kubectl rollout undo deployment/fedchenko-app`, затем
снова проверьте статус. Тег с SHA фиксирует точный образ; `latest` может
указывать на разные сборки в разное время.

На предварительном локальном стенде проверка rolling update выполнена с образом `sha-67599d0` после
[успешного CI](https://github.com/mlproger/maxim-k8s/actions/runs/48319085249):
`GET /` показал `version: 1.1`. После `kubectl rollout undo` образ вернулся к
`sha-5b87d6f`, ответ — к `version: 1.0`. До обновления поды были распределены
2/2; после отката финальный снимок показал 1/3, при этом оба узла оставались
`Ready` и приложение работало на обоих. Фактические выводы этого этапа находятся в
`solutions/reports/lab-6/evidence/local-rehearsal/`.
