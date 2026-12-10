// Üretilen CV PDF'ini telefona kaydeder ve PDF görüntüleyicide açar.
import 'dart:io';

import 'package:open_filex/open_filex.dart';
import 'package:path_provider/path_provider.dart';

import 'api.dart';
import 'models.dart';

/// Dosya adı: "Şirket - Pozisyon - CV.pdf" (dosya sisteminde sorun çıkaran karakterler atılır).
String pdfFileName(GeneratedCv cv) {
  final parts = [cv.company, cv.jobTitle].where((s) => s.trim().isNotEmpty).join(' - ');
  final base = (parts.isEmpty ? 'CV' : '$parts - CV')
      .replaceAll(RegExp(r'[\\/:*?"<>|]+'), ' ')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();
  final short = base.length > 90 ? base.substring(0, 90).trim() : base;
  return '$short.pdf';
}

/// PDF'i indirir, uygulamanın belgeler klasörüne yazar ve açar. Kaydedilen dosyanın yolunu döndürür.
Future<String> downloadAndOpenPdf(Api api, GeneratedCv cv) async {
  final bytes = await api.pdfBytes(cv.id);
  if (bytes.length < 5 || String.fromCharCodes(bytes.sublist(0, 5)) != '%PDF-') {
    throw ApiException('Sunucudan gelen dosya PDF değil.');
  }
  final dir = Directory('${(await getApplicationDocumentsDirectory()).path}${Platform.pathSeparator}CVler');
  await dir.create(recursive: true);
  final file = File('${dir.path}${Platform.pathSeparator}${pdfFileName(cv)}');
  await file.writeAsBytes(bytes, flush: true);
  final result = await OpenFilex.open(file.path, type: 'application/pdf');
  if (result.type == ResultType.noAppToOpen) {
    throw ApiException('PDF kaydedildi ama açacak uygulama yok. Bir PDF görüntüleyici yükleyin.');
  }
  return file.path;
}
