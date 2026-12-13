import 'dart:typed_data';

import '../../core/network/api_client.dart';
import '../models/interview.dart';

class InterviewRepository {
  InterviewRepository(this._api);

  final ApiClient _api;

  Future<InterviewDto> createInterview(String jobDescription) =>
      _api.createInterview(jobDescription);

  Future<ResumeUploadResult> uploadResume({
    required int interviewId,
    required String filename,
    required Uint8List bytes,
    required String contentType,
  }) => _api.uploadResume(
    interviewId: interviewId,
    filename: filename,
    bytes: bytes,
    contentType: contentType,
  );

  Future<QuestionDto> getNextQuestion(int interviewId, int? lastQuestionId) =>
      _api.getNextQuestion(
        interviewId: interviewId,
        lastQuestionId: lastQuestionId,
      );

  Future<AnswerDto> submitAnswer({
    required int interviewId,
    required int questionId,
    required String answer,
  }) => _api.submitAnswer(
    interviewId: interviewId,
    questionId: questionId,
    answer: answer,
  );

  Future<AnswerEvaluation> evaluateAnswer({
    required int interviewId,
    required int answerId,
  }) => _api.evaluateAnswer(interviewId: interviewId, answerId: answerId);

  Future<InterviewResults> getResults(int interviewId) =>
      _api.getResults(interviewId);

  Future<List<InterviewSummary>> listHistory() => _api.listInterviewHistory();
}
