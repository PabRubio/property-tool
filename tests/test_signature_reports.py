"""The approved design is a renderer contract, not a Bromley-only template."""
import copy
import importlib.util
import hashlib
import json
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from PIL import Image

from screening.reports import generate_report
from screening.store import Store
from test_lacewing_updates import build, pdf_text, pages


class SignatureReports(unittest.TestCase):
    def test_investment_tables_share_column_centres_and_time_runs_across(self):
        from test_commercial_reports import commercial_record
        for commercial, record in [(False,build()),(True,commercial_record())]:
            with self.subTest(commercial=commercial), tempfile.TemporaryDirectory() as folder:
                artifacts=generate_report(record,folder)
                pdf=Path(folder)/artifacts['pdf']
                xml=subprocess.check_output(['pdftotext','-bbox',str(pdf),'-'])
                pages=[p for p in ET.fromstring(xml).iter() if p.tag.endswith('page')]
                self.assertEqual([float(p.get('width'))>float(p.get('height')) for p in pages],
                                 [True]*10)
                text=pdf_text(pdf).split('\f')
                self.assertIn('Target yield',text[0])
                self.assertIn('Site checks with cited evidence',text[5])
                self.assertIn('Purchase price against matched sales',text[7])
                self.assertIn('Stamp duty by rate band',text[9])
                if commercial:
                    self.assertIn('0 of 7 site checks have a cited source',text[5])
                    self.assertIn('No matches',text[7])
                    self.assertIn('5% on £25,000',text[9])
                self.assertIn('First-year scheduled rent',text[3])
                self.assertIn('Risk scorecard',text[8])
                self.assertIn('Overall risk',text[8])
                score_words=[w for w in pages[8].iter() if w.tag.endswith('word')]
                title_end=next(w for w in score_words if w.text=='scorecard')
                badge_start=next(w for w in score_words if w.text=='Overall')
                gap=float(badge_start.get('xMin'))-float(title_end.get('xMax'))
                self.assertGreaterEqual(gap,4)
                self.assertLessEqual(gap,14)
                self.assertLess(float(badge_start.get('yMin')),float(title_end.get('yMax')))
                self.assertGreater(float(badge_start.get('yMax')),float(title_end.get('yMin')))
                self.assertIn('Score',text[8])
                self.assertIn('Borrowing',text[8])
                self.assertIn('Environment',text[8])
                self.assertIn('≥1.75',text[8])
                self.assertIn('<1.00',text[8])
                self.assertIn('≤40%',text[8])
                self.assertIn('A/B',text[8])
                self.assertNotIn('Lacewing scale:',text[8])
                self.assertNotIn(b'/Name /Help',pdf.read_bytes())
                self.assertNotIn('AI commentary has not been generated',text[4])
                if commercial:self.assertIn('Lease income',text[6])
                cost_words=[w for w in pages[9].iter() if w.tag.endswith('word')]
                chart_title=next(w for w in cost_words if w.text=='Known')
                assumptions_title=next(w for w in cost_words if w.text=='Effective')
                tax_title=next(w for w in cost_words if w.text=='Tax')
                note_end=next(w for w in cost_words if w.text.startswith('[assumptions,'))
                midpoint=float(pages[9].get('width'))/2
                self.assertLess(float(chart_title.get('xMin')),midpoint)
                self.assertGreater(float(chart_title.get('yMin')),float(note_end.get('yMax')))
                for heading in (assumptions_title,tax_title):
                    self.assertGreater(float(heading.get('xMin')),midpoint)
                words=[w for w in pages[3].iter() if w.tag.endswith('word')]
                header=next(w for w in words if w.text=='Month')
                same_line=lambda w,y: abs(float(w.get('yMin'))-y)<1.5
                periods=[w for w in words if same_line(w,float(header.get('yMin'))) and w.text.isdigit()]
                self.assertEqual([w.text for w in periods],list(map(str,range(1,13))))
                centre=lambda w:(float(w.get('xMin'))+float(w.get('xMax')))/2
                rent=next(w for w in words if w.text=='due')
                values=[w for w in words if same_line(w,float(rent.get('yMin'))) and w.text[0].isdigit()]
                for heading,amount in zip(periods,values):
                    self.assertAlmostEqual(centre(heading),centre(amount),delta=.4)
                self.assertEqual(len(values),13)

    def test_landscape_commercial_report_fits_full_comparable_tables(self):
        from test_commercial_reports import commercial_record
        from test_report_evidence import comp
        from screening.finance import analyse
        from screening.narrative import deterministic
        record=commercial_record()
        record['evidence']['comparables']=[
            dict(comp(i,kind),property_type='offices',asset_class='commercial',floor_area_basis='nia',
                 lease_terms='Tenant repairs',floor_area_sqm=100,address=f'{i+1} {kind.capitalize()} Street')
            for kind in ('rent','asking','sold') for i in range(5)]
        record['analysis']=analyse(record['inputs'],record['evidence'],record['mode'])
        record['narrative']=deterministic(record)
        with tempfile.TemporaryDirectory() as folder:
            pdf=Path(folder)/generate_report(record,folder)['pdf']
            text=pdf_text(pdf).split('\f')
            for kind,page in [('Asking',6),('Rent',7),('Sold',7)]:
                for i in range(5):self.assertIn(f'{i+1} {kind} Street',text[page])
    def edit_heading(self,record,original,replacement):
        key=hashlib.sha256(('heading\0'+original).encode()).hexdigest()[:20]
        record.setdefault('presentation',{}).setdefault('text',{})[key]=replacement

    def test_wrapped_page_title_stays_above_subtitle(self):
        r=build()
        self.edit_heading(r,'Returns and growth','Returns and growth assumptions for the property and comparison of investment performance')
        with tempfile.TemporaryDirectory() as folder:
            a=generate_report(r,folder)
            xml=subprocess.check_output(['pdftotext','-f','2','-l','2','-bbox',str(Path(folder)/a['pdf']),'-'],text=True)
            words=[w for w in ET.fromstring(xml).iter() if w.tag.endswith('word')]
            title_end=next(float(w.attrib['yMax']) for w in words if w.text=='performance')
            subtitle_start=next(float(w.attrib['yMin']) for w in words if w.text=='Rental')
            self.assertLess(title_end,subtitle_start)

    def test_overwide_chart_heading_is_rejected_before_publication(self):
        r=build()
        title='Monthly cash before income tax · downside scenarios'
        self.edit_heading(r,title,title+' — detailed comparison of the investment assumptions and expected property performance')
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError,'fixed ten-page layout'):
                generate_report(r,folder)
            self.assertEqual(list(Path(folder).iterdir()),[])

    def test_comparison_heading_edit_keeps_charts_and_tables(self):
        from test_report_evidence import comp
        from screening.finance import analyse
        r=build();r['evidence']['comparables']=[comp(1,'rent')]
        r['analysis']=analyse(r['inputs'],r['evidence'],r['mode'])
        self.edit_heading(r,'Top five completed sales — last 18 months','Recent completed sales')
        with tempfile.TemporaryDirectory() as folder:
            a=generate_report(r,folder)
            text=pdf_text(Path(folder)/a['pdf']).split('\f')[7]
            self.assertIn('Recent completed sales',text)
            self.assertIn('Advertised rents / month',text)

    def test_signature_layout_and_vector_cashflow_preserve_saved_analysis(self):
        record = build()
        analysis = copy.deepcopy(record['analysis'])
        with tempfile.TemporaryDirectory() as folder:
            artifacts = generate_report(record, folder)
            self.assertEqual(artifacts.get('report_style'), 'signature')
            self.assertEqual(artifacts['layout_version'], 10)
            path = Path(folder) / artifacts['pdf']
            self.assertEqual(pages(path), 10)
            text = pdf_text(path).split('\f')
            self.assertIn('The Signature Edition', text[0])
            self.assertIn('Ten-year annual cash-flow scenario', text[3])
            self.assertIn('First-year cash flow', text[3])
            self.assertIn('Rent due', text[3])
            self.assertIn('Monthly cash before income tax', text[4])
            self.assertIn('Known annual running-cost budgets', text[9])
            self.assertEqual(record['analysis'], analysis)
            prefix = Path(folder) / 'cover'
            subprocess.run(['pdftoppm', '-f', '1', '-l', '1', '-r', '72', '-singlefile',
                            '-png', str(path), str(prefix)], check=True, capture_output=True)
            im = Image.open(str(prefix) + '.png').convert('RGB')
            # Masthead, cream ground and split landscape cover.
            self.assertEqual(im.getpixel((400, 20)), (1, 44, 33))
            self.assertEqual(im.getpixel((400, 50)), (246, 241, 230))
            self.assertEqual(im.getpixel((40, 400)), (1, 44, 33))
            self.assertEqual(im.getpixel((600, 350)), (228, 221, 205))

    def test_restyle_preserves_analysis_dates_exports_and_history(self):
        self.assertIsNotNone(importlib.util.find_spec('screening.restyle_reports'))
        from screening.restyle_reports import restyle_report
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder)
            r=store.create(build()['inputs'],'demo')
            r.update({key:value for key,value in build().items() if key not in ('id','revision')})
            r['artifacts']=generate_report(r,store.folder(r['id']))
            r['artifacts'].update(layout_version=4,generated_at='2026-02-03T12:00:00+00:00')
            r['artifacts'].pop('report_style',None)
            r['approval']={'reviewer':'Saved reviewer'}
            r['status']='approved'
            store.save(r)
            before=copy.deepcopy(store.load(r['id']))
            old_pdf=store.folder(r['id'])/r['artifacts']['pdf']
            old_bytes=old_pdf.read_bytes()
            with patch('screening.finance.analyse',side_effect=AssertionError('No recalculation')):
                self.assertTrue(restyle_report(store,r['id']))
            after=store.load(r['id'])
            for key in ('id','revision','inputs','analysis','narrative','evidence','photos','approval','status'):
                self.assertEqual(after[key],before[key],key)
            for key in ('generated_at','sources_pdf','internal_review_pdf','cashflow_csv','cashflow_png','calculations_png'):
                self.assertEqual(after['artifacts'][key],before['artifacts'][key],key)
            self.assertEqual(old_pdf.read_bytes(),old_bytes)
            self.assertEqual(after['report_citations'],before['report_citations'])
            snapshot=next((store.folder(r['id'])/'history').glob('before-signature-*.json'))
            self.assertEqual(json.loads(snapshot.read_text()),before)
            text=pdf_text(store.folder(r['id'])/after['artifacts']['pdf'])
            self.assertIn('2026-02-03',text)
            self.assertIn('2024-08-03',text)
            self.assertEqual(pages(store.folder(r['id'])/after['artifacts']['pdf']),10)
            self.assertFalse(restyle_report(store,r['id']))
            self.assertEqual(store.load(r['id']),after)
            self.assertTrue(restyle_report(store,r['id'],force=True))
            refreshed=store.load(r['id'])
            self.assertEqual(refreshed['artifacts']['layout_version'],10)
            self.assertNotEqual(refreshed['artifacts']['pdf'],after['artifacts']['pdf'])
            self.assertEqual(refreshed['analysis'],before['analysis'])

    def test_failed_restyle_keeps_current_report_and_record(self):
        self.assertIsNotNone(importlib.util.find_spec('screening.restyle_reports'))
        from screening.restyle_reports import restyle_report
        with tempfile.TemporaryDirectory() as folder:
            store=Store(folder);r=store.create(build()['inputs'],'demo')
            r.update({key:value for key,value in build().items() if key not in ('id','revision')})
            r['artifacts']=generate_report(r,store.folder(r['id']))
            r['artifacts']['layout_version']=4
            store.save(r)
            before=(store.folder(r['id'])/'record.json').read_bytes()
            files=set(store.folder(r['id']).iterdir())
            with patch('screening.restyle_reports.render_report',side_effect=ValueError('fixed ten-page layout')):
                with self.assertRaisesRegex(ValueError,'fixed ten-page layout'):restyle_report(store,r['id'])
            self.assertEqual((store.folder(r['id'])/'record.json').read_bytes(),before)
            self.assertEqual(set(store.folder(r['id']).iterdir()),files)


if __name__ == '__main__':
    unittest.main()
