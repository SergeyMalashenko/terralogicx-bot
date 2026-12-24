<?php
/**
 * Resolve короткого кода deep-link: GET /api/resolve.php?code=ab12cd
 *   → 200 {"url": "https://www.avito.ru/..."} | 404 {"error": "not_found"}
 *
 * Вызывается Telegram-ботом при старте по ссылке ?start=u_<код>.
 */
declare(strict_types=1);

const DATA_FILE = __DIR__ . '/data/links.json';
const TTL_S = 7 * 24 * 3600;

header('Content-Type: application/json; charset=utf-8');

$code = trim((string)($_GET['code'] ?? ''));
if (!preg_match('/^[a-z0-9]{4,16}$/', $code)) {
    http_response_code(400);
    echo json_encode(['error' => 'bad_code']);
    exit;
}

$url = null;
if (is_file(DATA_FILE)) {
    $links = json_decode((string)file_get_contents(DATA_FILE), true);
    if (is_array($links) && isset($links[$code])) {
        $row = $links[$code];
        if (($row['ts'] ?? 0) >= time() - TTL_S) {
            $url = $row['url'] ?? null;
        }
    }
}

if ($url === null) {
    http_response_code(404);
    echo json_encode(['error' => 'not_found']);
    exit;
}
echo json_encode(['url' => $url], JSON_UNESCAPED_UNICODE);
