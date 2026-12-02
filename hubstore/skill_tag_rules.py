"""The purpose tags of the skill store and the words that suggest each one (used by hubstore/skill_tags.py).

Each tag is (id, label, keywords). A keyword is a regular expression matched case-insensitively at word boundaries, or (expression, scopes)
where scopes says where it counts: n = the skill's name, d = its description, b = the SKILL.md body. A plain expression counts everywhere.
Words that mean different things in different fields (design, test, variant, particle, handoff) are written as phrases, or kept to the
name, so a primer design skill is not called UI design. Bump RULES after any edit here and every stored skill is tagged again at the next start.
"""
RULES = 1

SKILL_TAGS = (
 ('security', 'Security', (
  r'security', r'secure', r'vulnerab(le|ility|ilities)', r'exploits?', r'threats?', r'threat model(s|ing)?', r'pen ?test(s|ing)?', r'penetration', r'attack(s|er|ers)?',
  r'attack surfaces?', r'malware', r'cves?', r'siem', r'soar', r'secops', r'detection (rules?|engineering|coverage)', r'yara(-l)?', r'xss', r'csrf',
  r'injection', r'sast', r'semgrep', r'sarif', r'guardrails?', r'incidents?', r'alert triage', r'threat hunt(ing)?', r'hunting', r'trust boundar(y|ies)',
  r'exploit chains?', r'false positives?', r'destructive commands?', r'secrets? scanning', r'hardening', r'least privilege',
  (r'mantis|secops|security', 'n'))),
 ('hub', 'AI Hub', (
  r'ai hub', r'aihub', r'hub (client|clients|projects?|handoffs?|portal|skills?|store)', r'agents now', r'claude duet', r'coding-agent handoffs?',
  r'desktop (opening|handoffs?)', r'handoff (popups?|receivers?)', r'multipart transfers?',
  (r'hub|aihub|duet', 'n'))),
 ('science', 'Science & lab', (
  r'scientific', r'science', r'biolog(y|ical)', r'bio(informatics|medical|tech)?', r'genom(e|es|ic|ics)', r'genes?', r'genetic', r'proteins?', r'protein (language )?models?', r'protein (generation|design|structures?|folding|sequences?)', r'folding', r'cells?',
  r'single-cell', r'cellular', r'rna(-seq)?', r'dna', r'sequenc(e|es|ing)', r'molecul(e|es|ar)', r'chemistry', r'chemical', r'cheminformatics', r'compounds?',
  r'drugs?', r'clinical', r'patients?', r'medical', r'medicine', r'pathology', r'histolog(y|ical)', r'microscopy', r'neuro(science|imaging)?', r'brain',
  r'(?<!spring )physics(?!-based)', r'quantum', r'astronom(y|ical)', r'astrophysics', r'materials (science|structures?|data)', r'crystal', r'batter(y|ies)', r'fluid (dynamics|mechanics|simulations?)', r'computational[- ]fluid', r'velocimetry', r'turbulen(t|ce)', r'vorticity',
  r'oceans?', r'geospatial', r'remote sensing', r'gis', r'laborator(y|ies)', r'lab', r'(lab|wet-lab|bench|biological|scientific|clinical|animal) experiments?', r'experimental (design|data|results|conditions|biology|physics|protocols?|contingencies|work)', r'assays?', r'pcr', r'qpcr',
  r'cryo-em', r'mass spectr(a|um|ometry)', r'spectra', r'metabol(ic|ism|omics|ites?)', r'proteomics', r'omics', r'phylogen(y|etic|etics)', r'taxonom(y|ic)',
  r'microbiome', r'isotopes?', r'nmr', r'cytometry', r'crispr', r'variant call(s|ing)?', r'vcf', r'snvs?', r'kinetic', r'thermodynamic', r'equilibri(a|um)',
  r'pharmaco(kinetic|dynamic)s?', r'ehr', r'healthcare', r'electronic health', r'dicom', r'imaging', r'ecology', r'climate', r'tumou?r', r'cancer', r'disease', r'gene expression',
  r'enzymes?', r'antibod(y|ies)', r'biochemi(cal|stry)', r'mathematics', r'symbolic math', r'units', r'measurement uncertainty', r'simulat(e|es|ion|ions) of',
  r'electrophysiolog(y|ical)', r'physiolog(y|ical)', r'ngs', r'bam', r'bigwig', r'chip-seq', r'therapeutics?', r'lab protocols?', r'protocols\.io', r'spike', r'iso (management|standards)', r'eln', r'lims')),
 ('mobile', 'Mobile & native', (
  r'ios', r'ipados', r'macos', r'android', r'iphone', r'ipad', r'mobile', r'react native', r'expo', r'swift(ui)?', r'flutter', r'tauri', r'electron',
  r'native apps?', r'phones?', r'galaxy', r'adb', r'watchos', r'app store', r'feel native')),
 ('graphics', '3D & graphics', (
  r'3d(?! (conformers?|structures?|coordinates|molecul\w*|protein\w*|genome\w*))', r'2d (render(ing|er)?|vector|graphics|drawing|scene)', r'three\.?js', r'webgl', r'webgpu', r'webxr', r'vr', r'babylon(\.?js)?', r'playcanvas',
  r'blender', r'spline', r'canvas', r'shaders?', r'particle (engine|effects?|systems?)', r'render(ing)? engine', r'game engines?', r'godot', r'pixi(\.?js)?',
  r'konva', r'zdog', r'vanta', r'substance', r'textur(e|es|ing)', r'meshes', r'scene ?graph', r'r3f', r'react three fiber', r'svg (drawing|graphics|renderer)',
  r'vector (drawing|graphics|animation)', r'image generation', r'generates? (or edits? )?images?')),
 ('animation', 'Animation & video', (
  r'animat(e|es|ed|ing|ion|ions|or|ors)', r'motion(?! (correction|capture data))', r'(page|view|route|css|smooth|ui|shared[- ]element|enter|exit) transitions?',
  r'tween(s|ing|js)?', r'easing', r'keyframes?', r'gsap', r'scrolltrigger', r'lottie', r'after effects', r'rive', r'remotion', r'manim', r'videos?',
  r'scroll(ing|-triggered)? (animations?|effects?|reveals?)', r'smooth scroll(ing)?', r'parallax', r'springs?', r'gestures?', r'swipe', r'micro-interactions?',
  r'interpolat(e|es|ion)', r'gifs?', r'captions?', r'frame budget', r'choreograph', r'clips?', r'mediabunny', r'timelines?',
  (r'ola|choreograph|scroll', 'n'))),
 ('design', 'UI & design', (
  r'ui', r'ux', r'user interfaces?', r'interfaces? design', r'(ui|ux|visual|web|interface|graphic|product|screen|brand|banner|slide|presentation) design',
  r'design (systems?|tokens?|engineering|review|reviews|reference|direction|polish|philosophy|documentation|handoff|file|files|intelligence|trends|principles)',
  r'designers?', r'typography', r'fonts?', r'figma', r'penpot', r'wcag', r'accessib(le|ility)', r'a11y', r'layouts?', r'branding', r'brand (voice|identity)',
  r'logos?', r'banners?', r'icons?', r'colou?r (palettes?|tokens?|systems?)', r'hig', r'human interface guidelines', r'mockups?', r'wireframes?',
  r'style guides?', r'visual (identity|hierarchy|polish|direction)', r'taste', r'polish', r'look(s|ing)? (generic|ai-generated)', r'infographics?',
  (r'(?<!experimental )(?<!primer )(?<!protein )design', 'n'))),
 ('web', 'Web dev', (
  r'react(?! native)', r'next\.?js', r'vue', r'svelte', r'angular', r'solid\.?js', r'front[- ]?end', r'html5?', r'css', r'tailwind(css)?',
  r'web ?apps?', r'websites?', r'web ?pages?', r'web (ui|interfaces?|development|components?|platform|framework)', r'landing pages?', r'javascript',
  r'typescript', r'npm', r'node\.?js', r'vite', r'jsx', r'tsx', r'dom', r'shadcn', r'radix', r'storybook', r'vercel', r'browser-based',
  r'in the browser', r'web workers?', r'service workers?', r'webkit', r'chromium', r'(react|ui|web|headless) (components?|primitives)',
  (r'cmdk|sonner|embla|floating ui|dnd kit|lucide|magic ui|barba|aos', 'nd'))),
 ('agents', 'AI & agents', (
  r'ai agents?', r'(?<!single-)(?<!multi-)agents?', r'agentic', r'llms?', r'large language models?', r'claude( code)?', r'(?-i:[Cc]odex)', r'opencode', r'gpt(-\d)?', r'gemini', r'openai',
  r'anthropic', r'prompts?', r'mcp', r'model context protocol', r'(create|creating|edit|editing|writing) (a |new )?skills', r'agents?\.md', r'claude\.md',
  r'browser automation', r'browser use', r'cdp', r'coding (agents?|harness)', r'nano banana', r'openrouter', r'ai models?', r'ai-generated', r'llm-assisted',
  r'hugging ?face', r'text generation', r'foundation models?', r'pre-?tool ?use', r'hooks? for (claude|agents?)',
  (r'skill|agent|ai|pi|browser use|autoskill', 'n'))),
 ('research', 'Research & papers', (
  r'papers?', r'literature', r'citations?', r'scholarly', r'scholar', r'academic', r'manuscripts?', r'peer[- ]review', r'journals?', r'preprints?', r'pubmed',
  r'arxiv', r'biorxiv', r'dois?', r'grants?', r'research (proposals?|questions?|briefs?|artifacts?|reports?|planning|work|posters?|talks?|datasets?)',
  r'hypothes(is|es)', r'systematic reviews?', r'scoping reviews?', r'literature reviews?', r'zotero', r'reference (libraries|library|managers?)',
  r'market research', r'deep research', r'evidence', r'conference', r'scientific (writing|claims|ideation|literature)',
  (r'research', 'n'))),
 ('data', 'Data & ML', (
  r'data ?frames?', r'pandas', r'polars', r'numpy', r'dask', r'vaex', r'sql', r'databases?', r'csv', r'parquet', r'etl', r'datasets?', r'tabular',
  r'data (analysis|science|pipelines?|processing|visuali[sz]ation)', r'exploratory (data )?analysis', r'statistic(s|al)', r'regression models?', r'forecast(s|ing)?',
  r'time[- ]series', r'machine[- ]learning', r'deep learning', r'neural networks?', r'pytorch', r'tensorflow', r'jax', r'scikit-learn', r'sklearn',
  r'reinforcement[- ]learning', r'model inference', r'fine-?tun(e|es|ing)', r'pretrained models?', r'survival (analysis|models?|workflows?)', r'censored', r'discrete-event', r'evolutionary algorithms?', r'nsga(-ii|-iii)?', r'(multi|many|single)?-?objective optimi[sz]ation', r'geo(pandas|series|dataframes?)', r'spatial (statistics|data|joins?)', r'dimensionality reduction', r'embeddings?', r'clustering', r'classification', r'visuali[sz]ations?', r'plots?', r'plotting',
  r'charts?', r'charting', r'matplotlib', r'seaborn', r'bayesian', r'mcmc', r'graphs? (analysis|neural|algorithms?|data|file formats?|theory)', r'network analysis', r'network/graph', r'networks and graphs', r'centrality', r'community detection', r'knowledge graphs?',
  r'optimi[sz]ation (problems?|algorithms?)', r'multi-objective', r'spreadsheets?', r'excel', r'shap', r'explainab(le|ility)', r'model training',
  r'big data', r'analytics', r'arrays?', r'zarr', r'hdf5', r'fiscal data', r'rest api for .* data', r'public data(sets?)?')),
 ('testing', 'Testing & debugging', (
  r'(?<!hypothesis )testing', r'tdd', r'test-driven', r'test-first', r'qa', r'playwright', r'unit tests?', r'e2e', r'end-to-end tests?', r'smoke tests?',
  r'test (suites?|stories|files|runners?|cases|data)', r'story tests', r'tests? (in|for) (real )?browsers?', r'debug(s|ging)?', r'bugs?', r'devtools',
  r'trace files?', r'worst-case data', r'reproducers?', r'regressions? (tests?|suites?)', r'performance regressions?', r'troubleshoot(s|ing)?',
  r'diagnos(e|es|ing|is) (why|bugs?|hard)', r'quality score', r'checks? (rendered|pages?|components?)',
  (r'test|tests|tdd|qa|playwright|debug|break|diagnos(e|ing)', 'n'))),
 ('code', 'Code quality', (
  r'refactor(s|ing)?', r'code reviews?', r'reviews? (code|ui code|my code)', r'clean code', r'code style', r'house style', r'(composition|design|component|react|coding) patterns', r'patterns that scale',
  r'performance', r'optimi[sz](e|es|ing|ation) (performance|code|bundles?)', r'migrat(e|es|ing|ion|ions)', r'upgrad(e|es|ing)', r'codebases?', r'source code',
  r'modular', r'audits? (code|codebases?)', r'lint(ing|er)?', r'type[- ]safety', r'data-race', r'idiomatic', r'composition', r'prop proliferation',
  r'readable', r'maintainab(le|ility)', r'software architecture', r'subprocess',
  (r'code|modular|write swift|composition', 'n'))),
 ('devops', 'DevOps & infra', (
  r'docker', r'compose (stacks?|files?)', r'docker compose', r'containers?', r'kubernetes', r'k8s', r'deploy(s|ing|ment|ments)?', r'ci/cd', r'ci (pipelines?|jobs?|workflows?)', r'continuous integration',
  r'github actions', r'web servers?', r'home servers?', r'self-host(ed|able|ing)', r'serverless', r'linux', r'systemd', r'at boot', r'cloud (platform|infrastructure|deploy(ment)?|gpus?)', r'gpus?',
  r'clusters?', r'hpc', r'slurm', r'infra(structure)?', r'terraform', r'nginx', r'ssh', r'venv', r'virtual environments?', r'pip', r'ensurepip', r'sudo',
  r'nextflow', r'nf-core', r'snakemake', r'workflow (managers?|engines?|orchestration)', r'staging', r'mirror(s|ing)?', r'backups?', r'cpus?',
  r'host (inventory|resources)', r'job schedulers?', r'mounts?', r'environment variables?')),
 ('writing', 'Writing & docs', (
  r'technical writing', r'writing (docs|documentation|documents|guides?|copy|papers?|manuscripts?|prose|for agents)', r'documentation', r'docs', r'readme', r'markdown', r'copywriting', r'blog', r'articles?', r'prose', r'slides?', r'slide decks?', r'presentations?',
  r'decks?', r'posters?', r'latex', r'pptx', r'powerpoint', r'pdfs?', r'docx', r'word documents?', r'diagrams?', r'mermaid', r'templates?',
  r'documents? (parsing|conversion)', r'converts? .* to markdown', r'messaging', r'brand voice', r'notes?', r'glossary', r'handoff annotations?',
  (r'writing|docs|slides|posters|report|reports', 'n'))),
 ('planning', 'Planning & decisions', (
  r'brainstorm(s|ing)?', r'ideation', r'(make|making|weigh|weighing|hard|big) (a |the )?decisions?', r'decision-making', r'decisions, ', r'what-if', r'scenario (analysis|planning)', r'scenarios', r'grill(s|ing)?', r'interview',
  r'stress-test', r'council', r'trade-?offs?', r'sharpen (a|the) plan', r'plans?,? (a )?decisions?', r'critical thinking', r'rival explanations',
  r'contingenc(y|ies)', r'perspectives?', r'study planning', r'designs? (studies|experiments)', r'before data is collected',
  (r'grill|oracle|council|brainstorm', 'n'))),
 ('hardware', 'Hardware & devices', (
  r'hardware', r'cameras?', r'sensors?', r'firmware', r'usb', r'bluetooth', r'ota', r'robots?', r'robotics', r'liquid[- ]handl(ing|er|ers)', r'cad',
  r'fabrication', r'manufactur(e|ing)', r'3d print(ing|ed)?', r'cnc', r'arduino', r'raspberry pi', r'drivers?', r'realsense', r'devices? (drivers?|firmware)',
  r'lab automation', r'instruments?', r'parametric')),
)

OTHER = ('other', 'Other')
