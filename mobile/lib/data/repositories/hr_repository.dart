import '../../core/network/api_client.dart';
import '../models/hr_interview.dart';

class HrRepository {
  HrRepository(this._api);

  final ApiClient _api;

  Future<HrSession> create({
    required String id,
    required HrCandidateProfile profile,
  }) => _api.createHrInterview(id: id, profile: profile);

  Future<HrSession> get(String id) => _api.getHrInterview(id);

  Future<HrSession> ask({
    required String id,
    required String question,
    required String requestId,
    required int expectedTurnCount,
  }) => _api.askHrCandidate(
    id: id,
    question: question,
    requestId: requestId,
    expectedTurnCount: expectedTurnCount,
  );

  Future<HrSession> finish(String id) => _api.finishHrInterview(id);
}
