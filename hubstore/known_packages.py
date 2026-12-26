"""Much used package names, for the look at new packages (hub 1.272.0, hubstore/new_packages.py): a new name that is one letter from one of these is said, because that
is how a planted package gets in. Names only, shipped with the hub and never fetched. A name that is itself on the list is never called a near one."""
import re

KP_NPM=frozenset('''react react-dom next nuxt vue svelte angular preact solid-js jquery lodash underscore ramda rxjs moment dayjs date-fns luxon axios node-fetch undici request superagent got cross-fetch
 express koa fastify hapi connect body-parser cookie-parser cors helmet morgan multer passport jsonwebtoken bcrypt bcryptjs argon2 dotenv cross-env cross-spawn execa shelljs commander yargs minimist
 inquirer chalk kleur colors picocolors ora debug winston pino bunyan log4js semver uuid nanoid classnames clsx prop-types redux react-redux redux-thunk redux-saga zustand mobx mobx-react immer
 reselect react-router react-router-dom react-query react-hook-form formik yup zod joi ajv styled-components tailwindcss postcss autoprefixer sass node-sass less stylus bootstrap webpack webpack-cli
 webpack-dev-server rollup vite esbuild parcel turbo gulp grunt browserify babel-core babel-loader babel-jest css-loader style-loader file-loader url-loader html-webpack-plugin typescript ts-node
 ts-jest ts-loader tslib tsx eslint prettier stylelint jest mocha chai sinon jasmine karma ava vitest cypress puppeteer puppeteer-core playwright supertest enzyme nyc istanbul husky lint-staged
 nodemon concurrently rimraf mkdirp glob minimatch fs-extra graceful-fs chokidar async bluebird promise through2 readable-stream inherits safe-buffer string-width strip-ansi ansi-styles ansi-regex
 supports-color wrap-ansi escape-string-regexp has-flag color-convert color-name camelcase decamelize lru-cache yallist once wrappy qs query-string form-data mime mime-types mime-db iconv-lite
 bytes depd statuses send serve-static finalhandler accepts negotiator cookie etag fresh on-finished ee-first parseurl vary ms is-number to-regex-range fill-range braces micromatch picomatch anymatch
 socket.io socket.io-client ws mongoose mongodb mysql mysql2 pg sequelize typeorm knex prisma redis ioredis sqlite3 better-sqlite3 graphql apollo-server apollo-client nodemailer handlebars ejs pug
 mustache marked markdown-it cheerio jsdom htmlparser2 parse5 xml2js fast-xml-parser yaml js-yaml ini toml csv-parse papaparse xlsx sharp jimp canvas three d3 chart.js echarts leaflet highlight.js
 prismjs codemirror monaco-editor quill draft-js slate swiper gsap framer-motion lottie-web storybook electron electron-builder react-native expo core-js regenerator-runtime object-assign whatwg-fetch
 fsevents node-gyp node-pre-gyp node-addon-api bindings nan aws-sdk firebase firebase-admin stripe twilio openai langchain crypto-js elliptic bn.js ethers web3 discord.js telegraf vuex vue-router pinia
 vuetify element-ui antd material-ui lucide-react react-icons react-select react-table recharts immutable validator slugify change-case pluralize deepmerge merge2 fast-glob fast-deep-equal
 json-schema-traverse acorn esprima escodegen estraverse esutils espree source-map source-map-support terser uglify-js cssnano serve http-server http-proxy http-proxy-middleware compression
 express-session express-validator lerna nx npm yarn pnpm npm-run-all patch-package event-stream events buffer process util assert path-to-regexp type-fest type-check type-is resolve resolve-from
 import-fresh globals ignore keyv flat-cache file-entry-cache optionator levn prelude-ls word-wrap punycode psl tough-cookie agent-base https-proxy-agent http-proxy-agent
 proxy-agent formidable busboy archiver adm-zip jszip tar unzipper color cookies table global globby ulid event-emitter lodash-es request-promise koa-router pify tar-fs parse-url jsesc'''.split())
KP_PYPI=frozenset('''requests urllib3 certifi idna charset-normalizer chardet httpx httpcore aiohttp websockets websocket-client flask django fastapi starlette uvicorn gunicorn tornado bottle pyramid
 sanic werkzeug jinja2 markupsafe itsdangerous click typer rich colorama termcolor tqdm tabulate numpy pandas scipy matplotlib seaborn plotly bokeh scikit-learn scikit-image sklearn-pandas statsmodels
 sympy networkx numba cython pillow opencv-python opencv-python-headless imageio torch torchvision torchaudio tensorflow keras jax jaxlib transformers tokenizers datasets accelerate diffusers
 sentence-transformers huggingface-hub openai anthropic langchain llama-index tiktoken xgboost lightgbm catboost nltk spacy gensim beautifulsoup4 bs4 lxml html5lib scrapy selenium playwright
 pyyaml toml tomli tomlkit simplejson orjson ujson msgpack protobuf grpcio grpcio-tools attrs pydantic pydantic-core marshmallow jsonschema cerberus python-dateutil pytz tzdata arrow pendulum
 sqlalchemy alembic psycopg2 psycopg2-binary psycopg asyncpg pymysql mysqlclient mysql-connector-python pymongo motor redis hiredis celery kombu billiard amqp pika boto3 botocore s3transfer awscli
 aiobotocore google-api-python-client google-auth google-cloud-storage google-cloud-bigquery azure-core azure-identity azure-storage-blob cryptography pycryptodome pycryptodomex pynacl bcrypt passlib
 pyjwt python-jose oauthlib requests-oauthlib authlib paramiko fabric netmiko scapy pyserial pyusb psutil pywin32 pyinstaller setuptools wheel pip virtualenv pipenv poetry poetry-core hatchling flit
 build twine packaging six typing-extensions importlib-metadata zipp filelock platformdirs distlib pluggy iniconfig pytest pytest-cov pytest-mock pytest-asyncio pytest-xdist coverage tox nox mock
 hypothesis faker factory-boy black isort flake8 pylint mypy ruff bandit autopep8 pycodestyle pyflakes pre-commit jupyter jupyterlab notebook ipython ipykernel nbconvert ipywidgets sphinx mkdocs
 mkdocs-material docutils markdown mistune pygments python-dotenv environs dynaconf hydra-core omegaconf loguru structlog sentry-sdk prometheus-client opentelemetry-api opentelemetry-sdk docker
 kubernetes ansible ansible-core salt openpyxl xlrd xlsxwriter python-docx python-pptx reportlab pypdf pypdf2 pdfminer-six weasyprint streamlit gradio dash discord-py python-telegram-bot slack-sdk
 tweepy praw stripe twilio sendgrid cffi pycparser greenlet gevent eventlet anyio sniffio h11 h2 wsproto multidict yarl frozenlist aiosignal async-timeout aiofiles aiosqlite cachetools joblib
 threadpoolctl cloudpickle dill dask distributed ray pyarrow fastparquet h5py tables pyspark polars duckdb elasticsearch opensearch-py web3 eth-account ccxt yfinance pexpect ptyprocess watchdog
 schedule apscheduler croniter humanize regex rapidfuzz fuzzywuzzy python-levenshtein shapely geopandas fiona pyproj folium djangorestframework django-cors-headers django-filter flask-cors
 flask-sqlalchemy flask-login python-multipart email-validator dnspython ldap3 pyopenssl service-identity twisted zope-interface semver tenacity retrying backoff markdown2 pymssql aiomysql pycrypto tablib jsonpickle toolz flask-wtf httplib2 pyasn1 uritools'''.split())
KP_SCOPES=frozenset('''types babel angular vue nuxt sveltejs react-native react-navigation reduxjs tanstack testing-library storybook typescript-eslint eslint jest rollup swc esbuild vitejs vitest
 mui emotion chakra-ui radix-ui headlessui heroicons fortawesome tailwindcss prisma apollo graphql-tools nestjs aws-sdk aws-cdk azure google-cloud firebase sentry openai anthropic-ai langchain
 modelcontextprotocol octokit actions docusaurus mdx-js playwright puppeteer electron capacitor ionic expo hapi fastify socket.io opentelemetry grpc nodelib npmcli isaacs sindresorhus discordjs solana
 ethersproject openzeppelin metamask'''.split())

def _kp_flat(s): return re.sub(r'[-_.]+','',s.lower())
def _kp_cuts(s): return {s}|{s[:i]+s[i+1:] for i in range(len(s))}
def _kp_index(names):
 out={}
 for n in names:
  for cut in _kp_cuts(_kp_flat(n)): out.setdefault(cut,set()).add(n)
 return out
_KP_INDEX={}; _KP_OWN={}   # by kind; the last project's own names
def _kp_one(a,b):
 """'' or how b differs from a: 'letter' (one letter added, gone or another) or 'swap' (two letters side by side changed places)."""
 if a==b or abs(len(a)-len(b))>1: return ''
 i=0
 while i<min(len(a),len(b)) and a[i]==b[i]: i+=1
 if len(a)==len(b):
  if a[i+1:]==b[i+1:]: return 'letter'
  return 'swap' if a[i:i+2]==b[i:i+2][::-1] and a[i+2:]==b[i+2:] else ''
 short,long=(a,b) if len(a)<len(b) else (b,a)
 return 'letter' if short[i:]==long[i+1:] else ''
def _kp_find(word,index,least=5):
 """(the name in the index that `word` is close to, how), or ('',''). Shorter than `least`, one letter says nothing."""
 flat=_kp_flat(word); hits=[]
 for cut in _kp_cuts(flat):
  for n in index.get(cut,()):
   other=_kp_flat(n); how='mark' if other==flat else _kp_one(flat,other) if min(len(flat),len(other))>=least else ''
   if how: hits.append((('mark','swap','letter').index(how),n,how))
 return min(hits)[1:] if hits else ('','')
def known_name(eco,name):
 """Whether this is a much used name itself (or one in a much used npm scope)."""
 if eco=='npm' and name.startswith('@'): return name[1:].split('/',1)[0].lower() in KP_SCOPES
 return name.lower() in (KP_NPM if eco=='npm' else KP_PYPI if eco=='pypi' else ())
def near_name(eco,name,own=()):
 """(the much used or own name that `name` looks like, how: letter, swap, mark (only a dash, a dot or an underscore) or scope), or ('','')."""
 if eco not in ('npm','pypi'): return '',''
 own={x for x in own if x and x!=name}
 if known_name(eco,name): return '',''
 if eco=='npm' and name.startswith('@'):
  scope=name[1:].split('/',1)[0].lower(); idx=_KP_INDEX.setdefault('scope',_kp_index(KP_SCOPES)); hit,how=_kp_find(scope,idx,4)
  if hit: return '@'+hit,'scope'
 else:
  idx=_KP_INDEX.get(eco)
  if idx is None: idx=_KP_INDEX[eco]=_kp_index(KP_NPM if eco=='npm' else KP_PYPI)
  hit=_kp_find(name,idx)
  if hit[0]: return hit
 if not own: return '',''
 key=frozenset(own); idx=_KP_OWN.get(key)
 if idx is None: _KP_OWN.clear(); idx=_KP_OWN[key]=_kp_index(own)
 return _kp_find(name,idx)
