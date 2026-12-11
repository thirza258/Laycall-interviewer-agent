import 'dart:convert';

import 'package:flutter/services.dart';

String _text(Object? value) => value is String ? value : '';

int _number(Object? value) => value is num ? value.toInt() : 0;

List<String> _textList(Object? value) => value is List
    ? value
          .whereType<String>()
          .map((item) => item.trim())
          .where((item) => item.isNotEmpty)
          .toList()
    : <String>[];

class CourseResource {
  const CourseResource({required this.title, required this.url});

  final String title;
  final String url;

  factory CourseResource.fromJson(Map<String, dynamic> json) =>
      CourseResource(title: _text(json['title']), url: _text(json['url']));
}

class CourseQuestion {
  const CourseQuestion({
    required this.id,
    required this.text,
    required this.focus,
    required this.guide,
    required this.courseId,
    required this.courseTitle,
    required this.lessonId,
    required this.category,
  });

  final String id;
  final String text;
  final String focus;
  final String guide;
  final String courseId;
  final String courseTitle;
  final String lessonId;
  final String category;

  factory CourseQuestion.fromJson(Map<String, dynamic> json) => CourseQuestion(
    id: _text(json['id']),
    text: _text(json['text']),
    focus: _text(json['focus']),
    guide: _text(json['guide']),
    courseId: _text(json['courseId']),
    courseTitle: _text(json['courseTitle']),
    lessonId: _text(json['lessonId']),
    category: _text(json['category']),
  );
}

class CourseLesson {
  const CourseLesson({
    required this.id,
    required this.key,
    required this.title,
    required this.summary,
    required this.steps,
    required this.example,
    required this.exercise,
    required this.questions,
    required this.minutes,
  });

  final String id;
  final String key;
  final String title;
  final String summary;
  final List<String> steps;
  final String example;
  final String exercise;
  final List<CourseQuestion> questions;
  final int minutes;

  factory CourseLesson.fromJson(Map<String, dynamic> json) => CourseLesson(
    id: _text(json['id']),
    key: _text(json['key']),
    title: _text(json['title']),
    summary: _text(json['summary']),
    steps: _textList(json['steps']),
    example: _text(json['example']),
    exercise: _text(json['exercise']),
    minutes: _number(json['minutes']),
    questions: json['questions'] is List
        ? (json['questions'] as List)
              .whereType<Map>()
              .map(
                (item) => CourseQuestion.fromJson(item.cast<String, dynamic>()),
              )
              .toList()
        : const <CourseQuestion>[],
  );
}

class Course {
  const Course({
    required this.id,
    required this.title,
    required this.description,
    required this.level,
    required this.category,
    required this.minutes,
    required this.lessons,
    required this.resources,
  });

  final String id;
  final String title;
  final String description;
  final String level;
  final String category;
  final int minutes;
  final List<CourseLesson> lessons;
  final List<CourseResource> resources;

  factory Course.fromJson(Map<String, dynamic> json) => Course(
    id: _text(json['id']),
    title: _text(json['title']),
    description: _text(json['description']),
    level: _text(json['level']),
    category: _text(json['category']),
    minutes: _number(json['minutes']),
    lessons: json['lessons'] is List
        ? (json['lessons'] as List)
              .whereType<Map>()
              .map(
                (item) => CourseLesson.fromJson(item.cast<String, dynamic>()),
              )
              .toList()
        : const <CourseLesson>[],
    resources: json['resources'] is List
        ? (json['resources'] as List)
              .whereType<Map>()
              .map(
                (item) => CourseResource.fromJson(item.cast<String, dynamic>()),
              )
              .toList()
        : const <CourseResource>[],
  );
}

/// The bundled learning library. Content is identical to the web app and
/// needs no account or network. Progress lives in local storage.
class CourseCatalog {
  CourseCatalog({
    required this.courses,
    required this.categories,
    required this.questions,
  });

  final List<Course> courses;
  final List<String> categories;
  final List<CourseQuestion> questions;
  late final Map<String, Course> _byId = {
    for (final course in courses) course.id: course,
  };
  late final Map<String, CourseQuestion> _questionsById = {
    for (final question in questions) question.id: question,
  };

  int get lessonCount =>
      courses.fold(0, (total, course) => total + course.lessons.length);

  Course? courseById(String id) => _byId[id];

  CourseQuestion? questionById(String id) => _questionsById[id];

  static Future<CourseCatalog> load() async {
    final raw = await rootBundle.loadString('assets/data/courses.json');
    final decoded = jsonDecodeObject(raw);
    return CourseCatalog.fromJson(decoded);
  }

  factory CourseCatalog.fromJson(Map<String, dynamic> json) {
    final rawCourses = json['courses'] is List
        ? (json['courses'] as List)
              .whereType<Map>()
              .map((item) => Course.fromJson(item.cast<String, dynamic>()))
              .toList()
        : <Course>[];
    final rawCategories = _textList(json['categories']);
    final categories = rawCategories.isNotEmpty
        ? rawCategories
        : rawCourses.map((course) => course.category).toSet().toList();
    final questions = [
      for (final course in rawCourses)
        for (final lesson in course.lessons) ...lesson.questions,
    ];
    return CourseCatalog(
      courses: rawCourses,
      categories: categories,
      questions: questions,
    );
  }

  List<Course> searchCourses(String query, {String? category}) {
    final words = query.toLowerCase().trim().split(RegExp(r'\s+'))
      ..removeWhere((word) => word.isEmpty);
    return courses.where((course) {
      if (category != null &&
          category.isNotEmpty &&
          course.category != category) {
        return false;
      }
      if (words.isEmpty) return true;
      final haystack = [
        course.title,
        course.description,
        course.category,
        course.level,
        for (final lesson in course.lessons) ...[
          lesson.title,
          lesson.summary,
          for (final question in lesson.questions) question.text,
        ],
      ].join(' ').toLowerCase();
      return words.every(haystack.contains);
    }).toList();
  }

  List<CourseQuestion> searchQuestions(String query, {String? category}) {
    final words = query.toLowerCase().trim().split(RegExp(r'\s+'))
      ..removeWhere((word) => word.isEmpty);
    return questions.where((question) {
      if (category != null &&
          category.isNotEmpty &&
          question.category != category) {
        return false;
      }
      if (words.isEmpty) return true;
      final haystack = [
        question.text,
        question.focus,
        question.guide,
        question.courseTitle,
        question.category,
      ].join(' ').toLowerCase();
      return words.every(haystack.contains);
    }).toList();
  }

  CourseQuestion dailyQuestion(DateTime date) {
    if (questions.isEmpty) {
      return const CourseQuestion(
        id: 'daily',
        text: 'What is the difference between horizontal and vertical scaling?',
        focus: 'Systems thinking',
        guide:
            'Compare adding more machines with adding capacity to one machine.',
        courseId: '',
        courseTitle: 'Daily practice',
        lessonId: '',
        category: 'Technical',
      );
    }
    final day = DateTime(date.year, date.month, date.day);
    final index = day.millisecondsSinceEpoch ~/ Duration.millisecondsPerDay;
    return questions[index.abs() % questions.length];
  }
}

/// Small JSON helper kept here so asset parsing stays testable.
Map<String, dynamic> jsonDecodeObject(String raw) {
  final decoded = jsonDecode(raw);
  if (decoded is! Map) {
    throw const FormatException('Expected a JSON object for course data.');
  }
  return decoded.cast<String, dynamic>();
}
