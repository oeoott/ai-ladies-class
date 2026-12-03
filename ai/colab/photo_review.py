"""A notebook-local review page. The caller supplies the already loaded tagging model."""
import base64
from datetime import datetime
from html import escape
from io import BytesIO
from pathlib import Path
import tempfile
import unicodedata

import ipywidgets as w
from PIL import Image, ImageDraw, ImageOps
import photo_tagging as pt


def text(value):
    return escape(unicodedata.normalize('NFC', str(value)))


CSS = '''<style>
.maeum-review{--ink:#244238;--muted:#4e6252;--green:#206246;--cream:#fff8e6;
 background:#e5f0e8;border-radius:24px;padding:24px;color:var(--ink);width:100%;max-width:1160px;
 box-sizing:border-box;font:15px/1.65 system-ui,-apple-system,"Noto Sans KR",sans-serif}
.maeum-review *{box-sizing:border-box}.maeum-review .widget-html-content{line-height:1.65}
.maeum-review h1{font-size:29px;line-height:1.3;margin:0 0 8px;letter-spacing:-1px;color:var(--ink)}
.maeum-review h2{font-size:18px;margin:0 0 10px;color:var(--ink)}
.maeum-review p{margin:4px 0;color:var(--muted)}.maeum-review small{color:var(--muted)}
.maeum-review .review-card{background:var(--cream);border:1px solid #d5ba87;border-radius:20px;
 padding:20px;box-shadow:0 3px 0 #d5ba8733;min-width:0}
.maeum-review .review-button,.maeum-review .widget-upload{min-height:44px;border-radius:12px;
 background:var(--cream);border:1px solid #b8c9b8;color:var(--ink);font-weight:600}
.maeum-review .review-primary{background:var(--green);color:#fffdf3;border-color:var(--green)}
.maeum-review button:focus-visible,.maeum-review select:focus-visible,.maeum-review input:focus-visible{
 outline:3px solid #155da4;outline-offset:2px}.maeum-review button:disabled{opacity:.45;cursor:default}
.maeum-review .widget-label{color:var(--muted)}
.maeum-review select,.maeum-review input,.maeum-review textarea{background:#fffdf5;color:var(--ink);
 border:1px solid #b8c9b8;border-radius:8px;font-size:14px}
.maeum-review select{padding:8px}.maeum-review select option{padding:7px}
.maeum-review .review-counts{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}
.maeum-review .review-counts span{background:#fff8e6;border:1px solid #d5ba87;border-radius:12px;
 padding:10px 18px;flex:1;min-width:110px}.maeum-review .review-counts b{font-size:24px;margin-right:8px}
.maeum-review .review-photo{width:100%;height:300px;object-fit:contain;background:#edf0e5;border-radius:12px}
.maeum-review .review-empty{min-height:300px;display:flex;align-items:center;justify-content:center;
 border:2px dashed #b8c9b8;border-radius:14px;color:var(--muted);text-align:center;padding:20px}
.maeum-review .review-badge{display:inline-block;background:#e4eddd;border-radius:20px;padding:3px 12px;
 font-weight:600;margin:7px 4px 8px 0}.maeum-review .review-reasons{background:#f7edcf;padding:8px 12px;
 border-radius:10px;margin:10px 0;color:#68572e}
.maeum-review .review-score{display:grid;grid-template-columns:50px 1fr 45px;align-items:center;gap:8px;
 margin:5px 0}.maeum-review .review-track{height:7px;background:#e6e8d7;border-radius:5px;overflow:hidden}
.maeum-review .review-track i{display:block;height:100%;background:#6d9973;border-radius:5px}
.maeum-review .review-status{background:#f7fbf4;border-radius:12px;padding:10px 14px;margin-top:12px}
.maeum-review .review-columns{gap:16px;align-items:stretch;flex-wrap:wrap}
.maeum-review .review-toolbar{gap:10px;align-items:center;flex-wrap:wrap}
</style>'''

REASONS = {'noFace':'얼굴을 찾지 못했어요', 'multiFace':'얼굴이 여러 개예요',
 'fileError':'사진 파일을 열지 못했어요', 'detectError':'얼굴 검출을 확인해 주세요',
 'inferenceError':'AI 분석을 확인해 주세요', 'lowConfidence':'추천 점수가 낮아요',
 'mismatch':'의도한 감정과 추천이 달라요', 'noIntended':'의도한 감정이 없어요'}


def preview_html(path, record=None):
    """Display filenames in browser text, never in a Matplotlib font."""
    if path is None:
        return '<div class="review-empty">사진을 추가하면<br>이곳에서 크게 확인할 수 있어요.</div>'
    try:
        with Image.open(path) as original:
            image = original.convert('RGB')
            if record and record.get('faceBox'):
                ImageDraw.Draw(image).rectangle(record['faceBox'], outline='#206246', width=max(2,image.width//180))
            image.thumbnail((720,720))
            output = BytesIO()
            image.save(output,format='JPEG',quality=85)
        data = base64.b64encode(output.getvalue()).decode('ascii')
        return f'<img class="review-photo" src="data:image/jpeg;base64,{data}" alt="{text(path.name)} 사진"><p>{text(path.name)}</p>'
    except Exception:
        return f'<div class="review-empty">사진을 열 수 없어요.<br>{text(path.name)}</div>'


def result_html(record):
    if not record:
        return '<h2>AI 추천</h2><p>새 사진 분석을 누르면 추천 감정을 볼 수 있어요.</p>'
    label = pt.LABELS_KO.get(record['aiTag'], '추천 없음')
    intended = pt.LABELS_KO.get(record['intended'], '미지정')
    rows = ''.join(f'<div class="review-score"><span>{pt.LABELS_KO[e]}</span>'
       f'<div class="review-track"><i style="width:{max(0,min(100,v*100)):.1f}%"></i></div>'
       f'<small>{v:.0%}</small></div>' for e,v in sorted((record.get('aiScores') or {}).items(),key=lambda x:-x[1]))
    reasons = ' · '.join(REASONS.get(reason,reason) for reason in record['reviewReasons'])
    note = f'<div class="review-reasons">{text(reasons)}</div>' if reasons else ''
    return f'<h2>AI 추천</h2><span class="review-badge">{text(label)}</span><small>의도한 감정: {text(intended)}</small>{rows}{note}<small>점수는 AI의 추천 강도이며, 최종 라벨은 사람이 정해요.</small>'


class PhotoReviewPage:
    def __init__(self, detect, classify, config, model_info, folder=None, records=None, metadata=None, download=None):
        self.detect,self.classify,self.config,self.model_info = detect,classify,config,model_info
        self.folder = Path(folder) if folder is not None else Path(tempfile.mkdtemp(prefix='maeum-review-'))
        self.folder.mkdir(parents=True,exist_ok=True)
        self.paths = {p.name:p for p in sorted(self.folder.iterdir()) if p.is_file() and p.suffix.lower() in pt.EXTENSIONS}
        self.records = {r['file']:dict(r) for r in (records or []) if r['file'] in self.paths}
        self.metadata = metadata or {}
        self.download = download
        self.drafts,self.current,self._rendering = {},None,False
        self.export_path = None
        self.upload = w.FileUpload(accept=','.join(pt.EXTENSIONS),multiple=True,description='사진 추가',icon='')
        self.analyze = w.Button(description='새 사진 분석')
        self.export = w.Button(description='JSON 내려받기')
        self.reviewer = w.Text(placeholder='검수자 이름',description='검수자',layout=w.Layout(width='250px'),style={'description_width':'55px'})
        self.filters = w.Dropdown(options=[('전체 사진','all'),('미검수','unreviewed'),('AI 검토 표시','flagged'),('확정','confirmed'),('제외','rejected')],layout=w.Layout(width='100%'))
        self.photos = w.Select(options=[],rows=9,layout=w.Layout(width='100%',height='315px'),description='사진',style={'description_width':'30px'})
        self.photo = w.HTML()
        self.result = w.HTML()
        self.label = w.Dropdown(options=[('최종 감정을 선택해 주세요',None)]+[(pt.LABELS_KO[e],e) for e in pt.EMOTIONS]+[('사용하지 않음','reject')],description='최종 감정',layout=w.Layout(width='100%'),style={'description_width':'70px'})
        self.note = w.Textarea(placeholder='검수 메모 (선택)',layout=w.Layout(width='100%',height='70px'))
        self.save = w.Button(description='검수 저장 · 다음',layout=w.Layout(width='100%'))
        self.previous = w.Button(description='이전 사진',layout=w.Layout(width='48%'))
        self.next = w.Button(description='다음 사진',layout=w.Layout(width='48%'))
        self.counts,self.status = w.HTML(),w.HTML()
        self.progress = w.IntProgress(min=0,max=1,value=0,layout=w.Layout(width='100%',display='none'))
        for button in [self.analyze,self.export,self.save,self.previous,self.next]: button.add_class('review-button')
        for button in [self.analyze,self.save]: button.add_class('review-primary')
        toolbar=w.HBox([self.upload,self.analyze,self.reviewer,self.export]);toolbar.add_class('review-toolbar')
        left=w.VBox([w.HTML('<h2>사진 목록</h2>'),self.filters,self.photos],layout=w.Layout(flex='1 1 205px',min_width='200px'));left.add_class('review-card')
        center=w.VBox([self.photo,w.HBox([self.previous,self.next])],layout=w.Layout(flex='2 1 300px',min_width='250px'));center.add_class('review-card')
        right=w.VBox([self.result,w.HTML('<h2 style="margin-top:18px">사람 검수</h2>'),self.label,self.note,self.save],layout=w.Layout(flex='1.4 1 260px',min_width='240px'));right.add_class('review-card')
        columns=w.HBox([left,center,right]);columns.add_class('review-columns')
        self.widget=w.VBox([w.HTML(CSS+'<small>마음숲 · 콘텐츠 도구</small><h1>감정 카드 사진 검수</h1><p>사진을 살펴보고, AI 추천에 사람의 확인을 더해요.</p>'),toolbar,self.counts,self.progress,columns,self.status,w.HTML('<small>가상 성인 얼굴 사진용 · 결과는 내려받아 보관해 주세요. Colab 런타임이 종료되면 작업 내용이 사라질 수 있어요.</small>')])
        self.widget.add_class('maeum-review')
        self.upload.observe(self._uploaded,names='value')
        self.filters.observe(lambda _:self.refresh(),names='value')
        self.photos.observe(self._selected,names='value')
        self.analyze.on_click(lambda _:self.analyze_pending())
        self.save.on_click(lambda _:self.save_review())
        self.previous.on_click(lambda _:self.move(-1))
        self.next.on_click(lambda _:self.move(1))
        self.export.on_click(lambda _:self.export_json())
        self.refresh()
        self.message('사진을 추가하거나, 이미 올린 사진에서 검수를 시작해 주세요.')

    def message(self,value):
        self.status.value=f'<div class="review-status" role="status">{text(value)}</div>'

    def _capture(self):
        if self.current is not None:
            self.drafts[self.current]=(self.label.value,self.note.value)

    def _selected(self,change):
        if not self._rendering:
            self._capture()
            self.current=change['new']
            self.render()

    def visible_names(self):
        f=self.filters.value
        def matches(name):
            record=self.records.get(name) or {}
            done=record.get('confirmedTag')
            return f=='all' or f=='unreviewed' and not done or f=='flagged' and record.get('aiNeedsReview') or f=='confirmed' and done and done!='reject' or f=='rejected' and done=='reject'
        return [name for name in self.paths if matches(name)]

    def refresh(self,preferred=None):
        self._capture()
        names=self.visible_names()
        selected=preferred if preferred in names else self.current if self.current in names else names[0] if names else None
        self._rendering=True
        def state(name):
            r=self.records.get(name)
            return '분석 전' if r is None else '제외' if r['confirmedTag']=='reject' else '확정' if r['confirmedTag'] else '미검수'
        self.photos.options=[(f'{state(name)} · {unicodedata.normalize("NFC",name)}',name) for name in names]
        self.photos.value=selected
        self.current=selected
        self._rendering=False
        confirmed=sum(bool(r['confirmedTag']) and r['confirmedTag']!='reject' for r in self.records.values())
        rejected=sum(r['confirmedTag']=='reject' for r in self.records.values())
        pending=len(self.paths)-confirmed-rejected
        self.counts.value='<div class="review-counts">'+''.join(f'<span><b>{v}</b>{label}</span>' for label,v in [('전체 사진',len(self.paths)),('미검수',pending),('확정',confirmed),('제외',rejected)])+'</div>'
        self.analyze.disabled=not any(name not in self.records for name in self.paths)
        self.export.disabled=not bool(self.records)
        self.render()

    def render(self):
        r=self.records.get(self.current)
        self.photo.value=preview_html(self.paths.get(self.current),r)
        self.result.value=result_html(r)
        self.label.value,self.note.value=self.drafts.get(self.current,(r.get('confirmedTag'),r.get('reviewNote') or '') if r else (None,''))
        self.label.disabled=self.note.disabled=self.save.disabled=r is None
        names=self.visible_names()
        index=names.index(self.current) if self.current in names else -1
        self.previous.disabled=index<=0
        self.next.disabled=index<0 or index>=len(names)-1

    def _uploaded(self,change):
        value=change['new']
        rows=[dict(v,name=name) for name,v in value.items()] if isinstance(value,dict) else value
        self.add_files([(row['name'],bytes(row['content'])) for row in rows])

    def add_files(self,files):
        added,skipped=0,[]
        for name,data in files:
            if name!=Path(name).name or '\\' in name or Path(name).suffix.lower() not in pt.EXTENSIONS or len(data)>25*1024*1024 or name in self.paths:
                skipped.append(name);continue
            try:
                with Image.open(BytesIO(data)) as image: image.verify()
            except Exception:
                skipped.append(name);continue
            path=self.folder/name
            path.write_bytes(data)
            self.paths[name]=path
            added+=1
        self.refresh()
        self.message(f'{added}장 추가했어요.'+(f' 중복·지원하지 않는 파일 {len(skipped)}개는 건너뛰었어요.' if skipped else ' 새 사진 분석을 눌러 주세요.'))

    def analyze_pending(self):
        names=[name for name in self.paths if name not in self.records]
        if not names:return
        self._capture()
        self.upload.disabled=self.analyze.disabled=self.export.disabled=True
        self.progress.max=len(names);self.progress.value=0;self.progress.layout.display=''
        failed=[]
        try:
            for i,name in enumerate(names):
                self.message(f'사진 분석 중 · {i+1}/{len(names)}')
                try:
                    self.records[name]=pt.tag_image(name,pt.load_rgb(self.paths[name]),self.detect,self.classify,self.config,metadata=self.metadata.get(name))
                except Exception: failed.append(name)
                self.progress.value=i+1
        finally:
            self.upload.disabled=False
            self.refresh()
        self.message('분석을 마쳤어요. 추천을 확인하고 최종 감정을 골라 주세요.' if not failed else f'{len(failed)}장을 열지 못했어요. 파일을 확인한 뒤 다시 분석해 주세요.')

    def save_review(self):
        if self.current not in self.records:return False
        if not self.reviewer.value.strip():self.message('검수자 이름을 입력해 주세요.');return False
        if not self.label.value:self.message('최종 감정을 선택해 주세요.');return False
        name=self.current
        names=self.visible_names();index=names.index(name)
        preferred=names[index+1] if index+1<len(names) else None
        self.records[name]=pt.confirm(self.records[name],self.label.value,self.reviewer.value.strip(),self.note.value.strip() or None)
        self.refresh(preferred)
        self.message(f'{unicodedata.normalize("NFC",name)} 검수를 저장했어요. JSON 내려받기로 결과를 보관해 주세요.')
        return True

    def move(self,delta):
        names=self.visible_names()
        if self.current in names:
            index=names.index(self.current)+delta
            if 0<=index<len(names):self.photos.value=names[index]

    def export_json(self):
        if not self.records:return None
        doc=pt.build_document(list(self.records.values()),self.config,self.model_info)
        path=pt.save(doc,self.folder/f'photo_tags_{datetime.now():%Y%m%d_%H%M%S_%f}.json')
        self.export_path=path
        unreviewed=sum(not r['confirmedTag'] for r in self.records.values())
        not_analyzed=len(self.paths)-len(self.records)
        self.message(f'JSON을 저장했어요. 미검수 {unreviewed}장도 미확정 상태로 포함돼요. 분석 전 {not_analyzed}장은 포함하지 않았어요.')
        if self.download:
            self.download(path)
        else:
            try:
                from google.colab import files
                files.download(str(path))
            except ImportError:
                from IPython.display import FileLink,display
                display(FileLink(str(path)))
        return path


def open_review_page(detect,classify,config,model_info,**kwargs):
    from IPython.display import display
    page=PhotoReviewPage(detect,classify,config,model_info,**kwargs)
    display(page.widget)
    return page
