import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:interviewer/core/network/api_client.dart';

void main() {
  test('OpenRouter key status uses the authenticated AI endpoint', () async {
    final calls = <http.Request>[];
    final client = MockClient((request) async {
      calls.add(request);
      final configured = request.method != 'DELETE';
      return http.Response(
        jsonEncode({
          'configured': configured,
          'masked_key': configured ? 'sk-or-…abcd' : null,
          'server_fallback_available': true,
        }),
        200,
        headers: {'content-type': 'application/json'},
      );
    });
    final api = ApiClient(baseUrl: 'https://example.test', client: client);

    final loaded = await api.getOpenRouterKey();
    expect(loaded.configured, isTrue);
    expect(loaded.maskedKey, 'sk-or-…abcd');
    expect(loaded.serverFallbackAvailable, isTrue);

    final saved = await api.saveOpenRouterKey('sk-or-v1-example-key');
    expect(saved.configured, isTrue);
    expect(calls.last.method, 'PUT');
    expect(calls.last.url.path, '/api/v1/ai/openrouter-key');
    expect(calls.last.body, contains('sk-or-v1-example-key'));

    final removed = await api.deleteOpenRouterKey();
    expect(removed.configured, isFalse);
    expect(calls.last.method, 'DELETE');
    expect(calls.last.url.path, '/api/v1/ai/openrouter-key');
  });
}
