"""See-through panels (hub 1.77.0): an optional, off-by-default setting in the Colours dialog (static/app.js) that lets the page show through
the sidebar, panels, tiles and pop-ups. static/palettes.css carries each palette's levels, worked out and contrast-checked by
portal_tests/palette_contrast.py; static/js/theme-boot.js sets html[data-glass] and html[data-glass-blur] from this browser's choice."""
import re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
__all__=['SeeThroughPanels']
ROOT=Path(__file__).resolve().parents[1]
LEVELS=('light','medium','strong')
def read(name): return (ROOT/name).read_text(encoding='utf-8')
BOOT_RUN=r'''
const fs=require('fs'),src=fs.readFileSync(process.argv[1],'utf8'),out=[];
for(const saved of JSON.parse(process.argv[2])){
  const ds={},store=saved||{};
  const document={documentElement:{dataset:ds}};
  const localStorage={getItem:k=>k in store?store[k]:null};
  const matchMedia=()=>({matches:false,addEventListener(){}});
  new Function('document','localStorage','matchMedia',src)(document,localStorage,matchMedia);
  out.push([ds.glass,ds.glassBlur]);
}
console.log(JSON.stringify(out));
'''
class SeeThroughPanels(unittest.TestCase):
 def test_palettes_css_is_the_generators_output_and_every_check_passes(self):
  with tempfile.TemporaryDirectory() as d:
   r=subprocess.run([sys.executable,str(ROOT/'portal_tests'/'palette_contrast.py'),str(Path(d)/'p.css')],capture_output=True,text=True,timeout=120,cwd=ROOT)
   self.assertEqual(r.returncode,0,r.stdout+r.stderr)
   self.assertIn(', 0 below target',r.stdout)
   self.assertEqual((Path(d)/'p.css').read_text(encoding='utf-8'),read('static/palettes.css'),'static/palettes.css is not what palette_contrast.py makes: rerun it')
 def test_every_palette_and_scheme_has_levels_that_only_let_more_through(self):
  css=read('static/palettes.css')
  blocks=[(sel,body) for sel,body in re.findall(r'(:root(?:\[data-palette=[a-z]+\]|:not\(\[data-palette\]\))\[data-scheme=(?:dark|light)\])\{([^}]*)\}',css) if '--glass-light:' in body]
  self.assertEqual(len(blocks),len(re.findall(r'\.pal-swatch\.pal-[a-z]+\{',css))*2)   # every palette (Default included) in both schemes
  for sel,body in blocks:
   v=dict(x.split(':',1) for x in body.split(';'))
   for kind in ('glass-','glass-pop-'):
    got=[float(v['--'+kind+l].rstrip('%')) for l in LEVELS]
    self.assertTrue(all(40<=g<=100 for g in got),(sel,kind,got))
    self.assertEqual(got,sorted(got,reverse=True),(sel,kind,got))   # Medium never lets less through than Light, Strong never less than Medium
 def test_the_rules_apply_only_when_chosen_and_never_against_the_system(self):
  css=read('static/palettes.css')
  self.assertIn(':root{--glass:100%;--glass-pop:100%;',css)
  for l in LEVELS: self.assertIn(f':root[data-glass={l}]{{--glass:var(--glass-{l});--glass-pop:var(--glass-pop-{l})}}',css)
  self.assertIn(':root[data-glass-blur=off]{--glass-blur:none}',css)
  on=':root:is([data-glass=light],[data-glass=medium],[data-glass=strong])'
  for part in (' aside{background-color:color-mix(in srgb,var(--bg-side) var(--glass),transparent)',' :is(.panel:not(dialog .panel),.card:not(.is-archived),.glance-tile',' dialog{background-color:color-mix(in srgb,var(--surface) var(--glass-pop),transparent)'):
   self.assertIn(on+part,css)
  self.assertNotIn('[data-glass=off]',css)
  self.assertIn('@media (prefers-reduced-transparency:reduce),(prefers-contrast:more),(forced-colors:active),print{:root[data-glass]{--glass:100%!important;--glass-pop:100%!important;--glass-blur:none!important}}',css)
 @unittest.skipUnless(shutil.which('node'),'node is not installed')
 def test_theme_boot_reads_the_saved_choice_and_defaults_to_off(self):
  import json
  cases=[{},{'aihub-glass':'strong'},{'aihub-glass':'medium','aihub-glass-blur':'off'},{'aihub-glass':'bogus','aihub-glass-blur':'maybe'},{'aihub-glass':'off'}]
  r=subprocess.run(['node','-e',BOOT_RUN,str(ROOT/'static'/'js'/'theme-boot.js'),json.dumps(cases)],capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stderr)
  self.assertEqual(json.loads(r.stdout),[['off','on'],['strong','on'],['medium','off'],['off','on'],['off','on']])
 def test_the_colours_dialog_and_jump_to_offer_it(self):
  app=read('static/app.js')
  for part in ("read('aihub-glass',GLASS,'off')","read('aihub-glass-blur',BLUR,'on')","save('aihub-glass',v)","save('aihub-glass-blur',v)",
               "'See-through panels'","root.dataset.glass=glass","prefers-reduced-transparency: reduce","window.aihubColours={open}"):
   self.assertIn(part,app)
  self.assertIn("window.aihubColours.open('glass')",read('static/ui/command-palette.js'))
  self.assertIn('def glass_pass(',read('portal_tests/layout_check.py'))
if __name__=='__main__': unittest.main()
