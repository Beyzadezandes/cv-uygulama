// İlana özel CV: dil modeliyle (Ollama vb.) ya da şablonla yazdırma, üretilen CV'ler listesi.
// Referans Ana CV değişmez; sunucu yalnızca Ana CV'deki gerçek bilgileri kullanır.
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api.dart';
import '../models.dart';
import '../pdf.dart';
import '../widgets/k_logo.dart';
import '../widgets/ui.dart';
import 'home.dart';

class CvsScreen extends StatefulWidget {
  const CvsScreen({super.key, required this.home});
  final HomeScreenState home;

  @override
  State<CvsScreen> createState() => CvsScreenState();
}

class CvsScreenState extends State<CvsScreen> {
  String? _opening;

  Future<void> _open(GeneratedCv cv) async {
    if (_opening != null) return;
    setState(() => _opening = cv.id);
    final messenger = ScaffoldMessenger.of(context);
    try {
      await downloadAndOpenPdf(widget.home.widget.api, cv);
    } on ApiException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(e.message), behavior: SnackBarBehavior.floating));
    } catch (e) {
      messenger.showSnackBar(SnackBar(content: Text('PDF açılamadı: $e'), behavior: SnackBarBehavior.floating));
    } finally {
      if (mounted) setState(() => _opening = null);
    }
  }

  static const _status = {
    'ready': ('Hazır', Icons.check_circle_outline, Color(0xFF2E9E6E)),
    'failed': ('Hata', Icons.error_outline, Color(0xFFC8664E)),
  };

  @override
  Widget build(BuildContext context) {
    final home = widget.home;
    final cvs = home.cvs;
    return RefreshIndicator(
      onRefresh: home.refresh,
      child: cvs.isEmpty
          ? ListView(padding: const EdgeInsets.all(32), children: [
              const SizedBox(height: 60),
              const Icon(Icons.description_outlined, size: 48, color: Palette.aqua),
              const SizedBox(height: 12),
              const Text('Henüz üretilmiş CV yok.', textAlign: TextAlign.center, style: TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              const Text('Bir ilanı açıp "İlana özel CV yaz" deyin.', textAlign: TextAlign.center),
              const SizedBox(height: 16),
              Center(child: FilledButton.tonal(onPressed: () => home.goTo(1), child: const Text('İlanlara git'))),
            ])
          : ListView.builder(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 110),
              itemCount: cvs.length,
              itemBuilder: (_, i) {
                final cv = cvs[i];
                final status = _status[cv.status] ?? ('Hazırlanıyor', Icons.hourglass_top, Palette.lavender);
                return RiseIn(
                  index: i,
                  child: Card(
                    margin: const EdgeInsets.only(bottom: 8),
                    child: ListTile(
                      onTap: cv.status == 'ready' ? () => _open(cv) : null,
                      trailing: cv.status != 'ready'
                          ? null
                          : _opening == cv.id
                              ? const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))
                              : IconButton(
                                  tooltip: 'PDF’i indir ve aç',
                                  icon: const Icon(Icons.download_outlined),
                                  onPressed: () => _open(cv),
                                ),
                      leading: Icon(status.$2, color: status.$3),
                      title: Text(cv.jobTitle.isEmpty ? 'CV' : cv.jobTitle, maxLines: 2, overflow: TextOverflow.ellipsis),
                      subtitle: Text(
                        [cv.company, status.$1, cv.language.toUpperCase(), _date(cv.updatedAt)]
                            .where((s) => s.isNotEmpty)
                            .join(' · '),
                      ),
                    ),
                  ),
                );
              },
            ),
    );
  }
}

String _date(String iso) {
  final d = DateTime.tryParse(iso)?.toLocal();
  if (d == null) return '';
  String two(int v) => v.toString().padLeft(2, '0');
  return '${two(d.day)}.${two(d.month)}.${d.year} ${two(d.hour)}:${two(d.minute)}';
}

class TailorScreen extends StatefulWidget {
  const TailorScreen({super.key, required this.api, required this.job, required this.onSaved});
  final Api api;
  final Job job;
  final Future<void> Function() onSaved;

  @override
  State<TailorScreen> createState() => _TailorScreenState();
}

class _TailorScreenState extends State<TailorScreen> {
  Map<String, dynamic>? _llm;
  Tailored? _result;
  bool _writing = false;
  bool _savingPdf = false;
  bool _pdfReady = false;

  bool get _hasJobPage => widget.job.applyUrl.startsWith('https://') || widget.job.applyUrl.startsWith('http://');

  Future<void> _openJobPage() async {
    final ok = await launchUrl(Uri.parse(widget.job.applyUrl), mode: LaunchMode.externalApplication);
    if (!ok && mounted) setState(() => _error = 'İlan sayfası açılamadı.');
  }
  String? _error;
  String? _note;

  bool get _llmReady => _llm?['configured'] == true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final health = await widget.api.health();
      final detail = await widget.api.job(widget.job.id);
      if (!mounted) return;
      setState(() {
        _llm = health['crowdai'] is Map ? Map<String, dynamic>.from(health['crowdai']) : {};
        _result = detail.application;
      });
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _write({required bool model}) async {
    setState(() {
      _writing = true;
      _error = null;
      _note = null;
    });
    try {
      final result = await widget.api.tailor(widget.job.id, provider: model ? 'crowdai' : 'local', regenerate: _result != null);
      HapticFeedback.mediumImpact();
      setState(() => _result = result);
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _writing = false);
    }
  }

  Future<void> _makePdf() async {
    setState(() {
      _savingPdf = true;
      _error = null;
    });
    try {
      final cv = await widget.api.generateCv(widget.job.id);
      await widget.onSaved();
      if (cv.status != 'ready') {
        setState(() => _error = cv.error.isNotEmpty ? cv.error : 'PDF oluşturulamadı.');
        return;
      }
      if (mounted) setState(() => _pdfReady = true);
      if (mounted) {
        await showConfirmedDialog(
          context,
          message: '“${widget.job.title}” ilanına özel CV, PDF olarak kaydedildi. '
              'CV’lerim sekmesinden yeniden açabilirsiniz.',
        );
      }
      await downloadAndOpenPdf(widget.api, cv);
      if (mounted) {
        setState(() => _note = 'PDF telefonunuza kaydedildi ve açıldı; “CV’lerim” sekmesinden yeniden açabilirsiniz. '
            'Başvuru sizin onayınız olmadan gönderilmez.');
      }
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (e) {
      if (mounted) setState(() => _error = 'PDF açılamadı: $e');
    } finally {
      if (mounted) setState(() => _savingPdf = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final r = _result;
    return Scaffold(
      appBar: AppBar(title: const Text('İlana özel CV')),
      body: Stack(children: [
        const AmbientBackground(),
        ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 40), children: [
          Text(widget.job.title, style: theme.textTheme.titleLarge),
          Text(widget.job.company, style: TextStyle(color: Palette.slate.withValues(alpha: 0.65))),
          const SizedBox(height: 12),
          _LlmStatus(llm: _llm),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: _writing || _llm == null || !_llmReady ? null : () => _write(model: true),
            icon: const Icon(Icons.auto_awesome),
            label: Text(r == null ? 'Dil modeliyle yaz' : 'Dil modeliyle yeniden yaz'),
          ),
          const SizedBox(height: 8),
          OutlinedButton(
            onPressed: _writing || _llm == null ? null : () => _write(model: false),
            child: const Text('Şablonla üret'),
          ),
          if (_error != null) ...[const SizedBox(height: 12), ErrorBanner(message: _error!)],
          if (_note != null) ...[
            const SizedBox(height: 12),
            Card(child: ListTile(leading: const Icon(Icons.check_circle_outline, color: Color(0xFF2E9E6E)), title: Text(_note!))),
          ],
          const SizedBox(height: 16),
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 350),
            child: _writing
                ? const _Writing(key: ValueKey('writing'))
                : r == null
                    ? const SizedBox.shrink()
                    : Column(key: ValueKey(r.cvText.hashCode), crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                        Text(r.byModel ? 'Dil modeli yazdı${r.model.isEmpty ? '' : ' (${r.model})'}' : 'Şablonla üretildi',
                            style: TextStyle(fontSize: 12.5, color: Palette.slate.withValues(alpha: 0.6))),
                        const SizedBox(height: 6),
                        _Section(title: 'Özgeçmiş', text: r.cvText),
                        if (r.coverLetter.isNotEmpty) _Section(title: 'Kapak yazısı', text: r.coverLetter),
                        const SizedBox(height: 8),
                        FilledButton.tonalIcon(
                          onPressed: _savingPdf ? null : _makePdf,
                          icon: const Icon(Icons.picture_as_pdf_outlined),
                          label: Text(_savingPdf ? 'PDF hazırlanıyor…' : 'PDF oluştur ve indir'),
                        ),
                        if (_pdfReady && _hasJobPage) ...[
                          const SizedBox(height: 10),
                          FilledButton.icon(
                            onPressed: _openJobPage,
                            icon: const Icon(Icons.open_in_new),
                            label: const Text('İlan sayfasına git ve başvur'),
                          ),
                          const SizedBox(height: 4),
                          Text('Başvuruyu ilan sayfasında siz gönderirsiniz; uygulama sizin adınıza başvurmaz.',
                              textAlign: TextAlign.center,
                              style: TextStyle(fontSize: 12, color: Palette.slate.withValues(alpha: 0.6))),
                        ],
                      ]),
          ),
        ]),
      ]),
    );
  }
}

class _LlmStatus extends StatelessWidget {
  const _LlmStatus({required this.llm});
  final Map<String, dynamic>? llm;

  @override
  Widget build(BuildContext context) {
    if (llm == null) return const LinearProgressIndicator();
    final ready = llm!['configured'] == true;
    return Card(
      child: ListTile(
        leading: Icon(Icons.circle, size: 14, color: ready ? const Color(0xFF2E9E6E) : Palette.slate.withValues(alpha: 0.3)),
        title: Text(ready ? 'Yazıcı: ${llm!['model'] ?? ''}' : 'Dil modeli ayarlı değil'),
        subtitle: Text(ready
            ? 'Ana CV’nizdeki gerçek bilgileri ilana göre yeniden yazar; olmayan yetkinlik eklenemez.'
            : 'Sunucuda Ollama kurulup .env içine LLM_BASE_URL ve LLM_MODEL yazılınca açılır. Şimdilik şablonla üretebilirsiniz.'),
      ),
    );
  }
}

class _Writing extends StatefulWidget {
  const _Writing({super.key});
  @override
  State<_Writing> createState() => _WritingState();
}

class _WritingState extends State<_Writing> {
  static const lines = ['İlan okunuyor…', 'Ana CV’deki deneyimler eşleştiriliyor…', 'Metin yazılıyor…', 'Doğrulama yapılıyor…'];
  int _i = 0;
  late final Timer _timer = Timer.periodic(const Duration(milliseconds: 2200), (_) => setState(() => _i = (_i + 1) % lines.length));

  @override
  void initState() {
    super.initState();
    _timer;
  }

  @override
  void dispose() {
    _timer.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(children: [
          const KLogo(size: 72, alive: true),
          const SizedBox(height: 12),
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 300),
            child: Text(lines[_i], key: ValueKey(_i), style: const TextStyle(fontWeight: FontWeight.w600)),
          ),
          const SizedBox(height: 10),
          const LinearProgressIndicator(),
          const SizedBox(height: 8),
          Text('Yerel model birkaç dakika sürebilir.', style: TextStyle(fontSize: 12, color: Palette.slate.withValues(alpha: 0.55))),
        ]),
      ),
    );
  }
}

/// Metin daktilo gibi belirir (hareketi azalt açıksa doğrudan gösterilir).
class _Section extends StatelessWidget {
  const _Section({required this.title, required this.text});
  final String title;
  final String text;

  @override
  Widget build(BuildContext context) {
    final reduce = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium)),
            IconButton(
              tooltip: 'Kopyala',
              icon: const Icon(Icons.copy, size: 18),
              onPressed: () {
                Clipboard.setData(ClipboardData(text: text));
                ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Kopyalandı')));
              },
            ),
          ]),
          TweenAnimationBuilder<double>(
            tween: Tween(begin: reduce ? 1 : 0, end: 1),
            duration: Duration(milliseconds: (text.length * 4).clamp(300, 2600)),
            builder: (_, t, __) => SelectableText(
              text.substring(0, (text.length * t).round()),
              style: const TextStyle(height: 1.45),
            ),
          ),
        ]),
      ),
    );
  }
}
