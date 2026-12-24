<?php
/**
 * Shortener ссылок на объявления для deep-link в Telegram-бота.
 *
 * POST /api/shorten.php  {"url": "https://www.avito.ru/..."}
 *   → 200 {"code": "ab12cd", "start": "u_ab12cd",
 *          "bot": "https://t.me/terra_logic_x_bot?start=u_ab12cd"}
 *
 * Хранилище — JSON-файл data/links.json (рядом, закрыт .htaccess).
 * Rate limit: 30 кодов в час с одного IP. TTL записи — 7 суток.
 */
declare(strict_types=1);

const DATA_FILE = __DIR__ . '/data/links.json';
const TTL_S = 7 * 24 * 3600;
const RATE_LIMIT_PER_HOUR = 30;
const BOT = 'terra_logic_x_bot';
const ALLOWED_HOSTS = [
    'avito.ru', 'www.avito.ru', 'm.avito.ru',
    'cian.ru', 'www.cian.ru',
    'domclick.ru', 'www.domclick.ru',
    'realty.yandex.ru', 'realty.ya.ru',
];

header('Content-Type: application/json; charset=utf-8');

function fail(int $status, string $error): never
{
    http_response_code($status);
    echo json_encode(['error' => $error], JSON_UNESCAPED_UNICODE);
    exit;
}

function load_links(): array
{
    if (!is_file(DATA_FILE)) {
        return [];
    }
    $raw = file_get_contents(DATA_FILE);
    $data = $raw ? json_decode($raw, true) : [];
    return is_array($data) ? $data : [];
}

function save_links(array $links): void
{
    $dir = dirname(DATA_FILE);
    if (!is_dir($dir)) {
        mkdir($dir, 0750, true);
    }
    file_put_contents(
        DATA_FILE,
        json_encode($links, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT),
        LOCK_EX
    );
}

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    fail(405, 'method_not_allowed');
}

$body = file_get_contents('php://input') ?: '';
$payload = json_decode($body, true);
$url = is_array($payload) ? trim((string)($payload['url'] ?? '')) : '';
if ($url === '' && isset($_POST['url'])) {
    $url = trim((string)$_POST['url']);
}
if ($url === '' || strlen($url) > 2000) {
    fail(400, 'url_required');
}

$parts = parse_url($url);
$host = strtolower((string)($parts['host'] ?? ''));
$scheme = strtolower((string)($parts['scheme'] ?? ''));
if ($scheme !== 'https' || !in_array($host, ALLOWED_HOSTS, true)) {
    fail(422, 'host_not_allowed');
}

$ip = (string)($_SERVER['REMOTE_ADDR'] ?? 'unknown');
$now = time();
$links = load_links();

// purge протухших и подсчёт rate limit
foreach ($links as $code => $row) {
    if (($row['ts'] ?? 0) < $now - TTL_S) {
        unset($links[$code]);
    }
}
$recent = 0;
foreach ($links as $row) {
    if (($row['ip'] ?? '') === $ip && ($row['ts'] ?? 0) > $now - 3600) {
        $recent++;
    }
}
if ($recent >= RATE_LIMIT_PER_HOUR) {
    fail(429, 'rate_limited');
}

// идемпотентность: та же ссылка с того же IP — тот же код
foreach ($links as $code => $row) {
    if (($row['url'] ?? '') === $url) {
        echo json_encode([
            'code' => $code,
            'start' => 'u_' . $code,
            'bot' => 'https://t.me/' . BOT . '?start=u_' . $code,
        ], JSON_UNESCAPED_UNICODE);
        exit;
    }
}

$alphabet = 'abcdefghjkmnpqrstuvwxyz23456789'; // без 0/o/1/l/i
$code = '';
for ($attempt = 0; $attempt < 10; $attempt++) {
    $code = '';
    for ($i = 0; $i < 6; $i++) {
        $code .= $alphabet[random_int(0, strlen($alphabet) - 1)];
    }
    if (!isset($links[$code])) {
        break;
    }
}
$links[$code] = ['url' => $url, 'ts' => $now, 'ip' => $ip];
save_links($links);

echo json_encode([
    'code' => $code,
    'start' => 'u_' . $code,
    'bot' => 'https://t.me/' . BOT . '?start=u_' . $code,
], JSON_UNESCAPED_UNICODE);
