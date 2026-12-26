# Diagrams as agents write them (hub 1.303.0)

portal_tests/diagram_read_test.js reads every block and gives it its place. The sentence before a block says what is odd about it.

1 A plain plan.

```mermaid
graph TD
    A[Start] --> B{Is it working?}
    B -->|Yes| C[Great!]
    B -->|No| D[Debug]
    D --> B
```

2 A deploy pipeline from left to right, with an emoji and words in brackets.

```mermaid
flowchart LR
  dev[👩‍💻 Developer] -->|git push| gh[GitHub (main)]
  gh --> ci{CI passes?}
  ci -- yes --> build[Build image<br/>tag: sha]
  ci -- no --> fix[Fix & push again] --> gh
  build --> reg[(ghcr.io registry)]
  reg --> srv[[home server]]
  srv -.->|health check| ci
```

3 The usual picture of a web app, with subgraphs that arrows go in and out of.

```mermaid
graph TB
    subgraph Client["Client (Browser)"]
        UI[Portal UI]
        SW[Service Worker]
    end
    subgraph Server["Hub server"]
        API[/api/rpc/]
        MCP["MCP endpoint<br>/mcp"]
        AUTH{Signed in?}
        subgraph Storage
            DB[(SQLite)]
            BLOBS[(Blobs on disk)]
        end
    end
    subgraph Agents
        CC[Claude Code]
        CX[Codex]
        OC[OpenCode]
    end
    UI --> AUTH
    SW --> UI
    AUTH -->|yes| API
    AUTH -->|no| UI
    API --> DB & BLOBS
    CC & CX & OC --> MCP
    MCP --> DB
    MCP --> BLOBS
```

4 Semicolons, no indents, chains.

```mermaid
graph LR;
A-->B;
B-->C;
C-->D;D-->A;
A-->C;
```

5 Colours, classes and a style.

```mermaid
flowchart TD
    A[Request]:::entry --> B(Validate)
    B --> C{Cached?}
    C -->|hit| D[Return cached]:::good
    C -->|miss| E[Query DB]
    E --> F[Store in cache]
    F --> D
    B -->|invalid| G[400 error]:::bad
    classDef entry fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    classDef good fill:#c8e6c9
    classDef bad fill:#ffcdd2,stroke:#b71c1c,color:#000
    style E fill:#fff3e0,stroke:#e65100
    linkStyle 0 stroke:#ff3,stroke-width:4px
    click A "https://example.com" "Open"
    click B callback
```

6 Every shape.

```mermaid
flowchart TD
    a[rect] --> b(round) --> c([stadium]) --> d[[subroutine]]
    d --> e[(database)] --> f((circle)) --> g>flag]
    a --> h{diamond} --> i{{hexagon}} --> j[/lean/]
    j --> k[\back\] --> l[/trap\] --> m[\flip/] --> n(((double)))
```

7 Every arrow.

```mermaid
flowchart LR
    A --> B
    A --- C
    A -.-> D
    A ==> E
    A --o F
    A --x G
    A <--> H
    B -- text --> I
    C ---|text| I
    D -. text .-> I
    E == text ==> I
    F ~~~ I
    G ---> I
```

8 Front matter, a directive and comments.

```mermaid
---
title: Order "flow"
config:
  theme: forest
---
%%{init: {'theme': 'dark', 'themeVariables': {'primaryColor': '#ff0000'}}}%%
flowchart TD
    %% the happy path
    cart[Cart] --> pay[Pay] %% money
    pay --> ship[Ship]
```

9 Markdown words in quotes, and words over two lines.

```mermaid
flowchart LR
    A["`**Bold** and
    _slanted_ words`"] --> B["Line one
    line two"]
    B --> C["A quote: #quot;hi#quot; &amp; more"]
    C --> D["#9829; heart"]
```

10 A group that is joined as a whole, with a direction of its own.

```mermaid
flowchart LR
  subgraph TOP
    direction TB
    subgraph B1
        direction RL
        i1 -->f1
    end
    subgraph B2
        direction BT
        i2 -->f2
    end
  end
  A --> TOP --> B
  B1 --> B2
```

11 A decision tree with long questions.

```mermaid
graph TD
    Q1{Does the change touch the database schema?} -->|Yes| M[Write a migration that an older hub can also run]
    Q1 -->|No| Q2{Does it change what an agent sees through the MCP tools?}
    M --> Q2
    Q2 -->|Yes| D[Describe it in docs/ and in the tool's own text]
    Q2 -->|No| Q3{UI?}
    D --> Q3
    Q3 -->|Yes| L[Run portal_tests/layout_check.py at 390, 768, 980 and 1400 px]
    Q3 -->|No| T[python3 -m unittest test_hub]
    L --> T
    T --> R([Release])
```

12 Sign-in as a sequence.

```mermaid
sequenceDiagram
    participant U as User
    participant P as Portal
    participant I as IdP (Keycloak)
    participant D as Database
    U->>P: GET /
    P-->>U: 302 to /oauth/authorize
    U->>I: Sign in + 2FA
    I-->>P: code
    P->>+I: exchange code (PKCE)
    I-->>-P: id_token
    P->>D: find person by sub
    alt person is known
        D-->>P: row
        P-->>U: session cookie
    else not known
        P-->>U: 403 "ask an admin"
    end
    Note over U,P: The cookie lasts 12 hours
```

13 Loops, a break, activations and numbers.

```mermaid
sequenceDiagram
    autonumber
    actor Dev
    participant Hub
    participant Runner as Runner<br/>(eg-server)
    Dev->>Hub: checkpoint(revision 42)
    activate Hub
    Hub->>Hub: check secrets
    Hub-)Runner: deploy 42
    deactivate Hub
    loop every 5 s, at most 10 min
        Runner->>Runner: health check
        break it stays red
            Runner--xHub: failed, rolled back
        end
    end
    par tell the person
        Hub-->>Dev: push notice
    and write it down
        Hub-->>Hub: audit log
    end
    Note right of Runner: Keeps the last<br/>30 backups
```

14 A sequence that never says who takes part, with -> and ;.

```mermaid
sequenceDiagram
Alice->>John: Hello John, how are you?;
John-->>Alice: Great!;
Alice-)John: See you later!;
```

15 A sequence with boxes and notes on both sides.

```mermaid
sequenceDiagram
    title: Pairing a computer
    box Aqua Your computer
    participant C as aihub.py
    participant K as Keychain
    end
    box Hub
    participant H as Hub
    end
    C->>H: POST /pair {code}
    Note left of C: The code lives<br/>for 10 minutes
    H-->>C: key
    C->>K: keep the key
    opt first time
        C->>H: agent_status
    end
    critical save the revision
        C->>H: push
    option the hub is away
        C->>C: queue it
    end
    rect rgb(200, 220, 255)
        H-->>C: done
    end
```

16 States of a task.

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Claimed : a computer takes it
    Claimed --> Running
    Running --> Review : tests pass
    Running --> Failed : tests fail
    Failed --> Queued : retry (max 3)
    Review --> Done : approved
    Review --> Queued : sent back
    Done --> [*]
    note right of Review
        A person or the manager
        looks at the diff
    end note
```

17 States in states, a choice, a fork.

```mermaid
stateDiagram-v2
    direction LR
    state "Waiting for an agent" as wait
    state if_state <<choice>>
    state fork1 <<fork>>
    [*] --> wait
    wait --> if_state
    if_state --> fork1: free
    if_state --> wait : busy
    state Working {
        [*] --> Reading
        Reading --> Writing: plan ready
        Writing --> Reading: new facts
        Writing --> [*]
    }
    fork1 --> Working
    fork1 --> Log
    Working --> [*]
    Log --> [*]
```

18 Classes.

```mermaid
classDiagram
    class Animal {
        <<abstract>>
        +String name
        +int age
        +makeSound()* void
    }
    class Dog {
        +fetch(item: String) bool
    }
    class Cat
    Animal <|-- Dog : Inheritance
    Animal <|-- Cat
    Dog "1" --> "0..*" Toy : plays with
    Cat ..> Yarn
    Toy *-- Part
    Dog : -String breed
    note for Cat "Sleeps 16 hours"
```

19 Classes with generics, a namespace and an interface that is realised.

```mermaid
classDiagram
direction LR
namespace storage {
  class Store~T~ {
    -Map~str, T~ items
    +get(id) T
    +put(id, value: T) None
  }
  class Sqlite
}
class Repo
<<interface>> Repo
Repo <|.. Store~T~
Store~T~ <|-- Sqlite
Service o-- Repo : uses
Service --> Clock
```

20 Entities.

```mermaid
erDiagram
    CUSTOMER ||--o{ ORDER : places
    ORDER ||--|{ LINE-ITEM : contains
    CUSTOMER }|..|{ DELIVERY-ADDRESS : uses
    PRODUCT ||--o{ LINE-ITEM : "is ordered in"
    CUSTOMER {
        string name
        string custNumber PK
        string sector "public or private"
    }
    ORDER {
        int orderNumber PK
        int customer FK
        string deliveryAddress
    }
    LINE-ITEM {
        string productCode PK, FK
        int quantity
        float pricePerUnit
    }
```

21 A schema with one long table and a table joined to itself.

```mermaid
erDiagram
    projects ||--o{ checkpoints : has
    projects ||--o{ memories : keeps
    users ||--o{ project_members : "is in"
    projects ||--o{ project_members : "has"
    checkpoints ||--o{ files : lists
    files }o--|| blobs : "points to"
    tasks |o--o{ tasks : "waits for"
    projects ||--o{ tasks : board
    projects {
        text id PK
        text name
        text description
        int revision
        real created
        real archived
        text owner FK
    }
    checkpoints {
        text project FK
        int revision PK
        text summary
        text prompt
        text next_steps
        json metadata
    }
```

22 A pie.

```mermaid
pie title Where the time went
    "Reading code" : 42
    "Writing code" : 23.5
    "Waiting for CI" : 30
    "Meetings" : 4.5
```

23 A pie with its numbers and a sliver.

```mermaid
pie showData
  title Tokens by model
  "opus" : 1200000
  "sonnet": 800000
  "deepseek" : 3500
  "a very long name of a model that somebody gave it at home" : 40000
```

24 A plan with dates.

```mermaid
gantt
    title Thesis plan
    dateFormat  YYYY-MM-DD
    axisFormat %b %d
    excludes weekends
    section Research
    Read the papers           :done,    des1, 2026-01-06, 2026-01-20
    Pick a question           :active,  des2, after des1, 7d
    Milestone: proposal       :milestone, m1, after des2, 0d
    section Work
    Build the test bed        :crit, w1, after des2, 3w
    Collect data              :w2, after w1, 30d
    section Writing
    First draft               :after w2, 4w
    Hand in                   :milestone, 2026-06-15, 0d
```

25 A plan of one evening.

```mermaid
gantt
    dateFormat HH:mm
    axisFormat %H:%M
    section Upgrade
    Back up : b, 18:00, 30m
    Stop the hub : s, after b, 2m
    New image : after s, 15m
    Checks : 20m
```

26 A mind map.

```mermaid
mindmap
  root((AI Hub))
    Projects
      Revisions
      Files
        Canvas
        Markdown
    Agents
      ::icon(fa fa-robot)
      Claude Code
      Codex
      OpenCode
    Memory
      Hub-wide
      Per project
    Security
      SSO
      Audit log (signed)
      ["Secrets stay home"]
```

27 A small mind map with tabs.

```mermaid
mindmap
	Lab
		SOC
			Wazuh
			Suricata
		IAM
			Keycloak
```

28 A timeline.

```mermaid
timeline
    title History of the hub
    section 2025
        January : First version
        March : Skills : Memories
    section 2026
        June : Board
             : Sub agents
        December : Canvas : Notes : Diagrams in Markdown, drawn without a library
```

29 A Kubernetes picture, dotted and thick lines, many boxes on a level.

```mermaid
graph TD
    Internet((Internet)) ==> LB[Load balancer]
    LB ==> Ing[Ingress nginx]
    subgraph cluster [k8s cluster]
        Ing --> S1[svc/web]
        Ing --> S2[svc/api]
        S1 --> P1[web-1] & P2[web-2] & P3[web-3]
        S2 --> A1[api-1] & A2[api-2]
        A1 & A2 --> R[(redis)]
        A1 & A2 --> PG[(postgres)]
        PG -.-> BK[backup cronjob]
    end
    BK -.->|nightly| S3[(S3 bucket)]
    A1 -.-> Vault{{Vault}}
```

30 Agents that hand work to each other, both ways.

```mermaid
flowchart TD
    M[Manager] -->|splits| W1[Worker 1]
    M -->|splits| W2[Worker 2]
    M -->|splits| W3[Worker 3]
    W1 -->|diff| M
    W2 -->|diff| M
    W3 -->|asks| M
    M --> R{Review}
    R -->|ok| Merge
    R -->|not yet| M
    Merge --> Deploy
    W1 --> W1
```

31 The slip of a single arrow, and words in quotes for names.

```mermaid
graph LR
"Raw logs" -> Parser
Parser -> "Normalised events"
"Normalised events" → Rules
```

32 No words, only names with dashes, dots and slashes.

```mermaid
graph TD
  client/aihub.py --> server.py
  server.py --> hubstore.boards
  server.py --> hubweb/board_ops.py
  hubweb/board_ops.py --> hubstore.boards
  my-node-1 --> my-node-2
```

33 Cyrillic, Japanese and Arabic words.

```mermaid
flowchart LR
  a[Начало] --> b[計画を立ててからコードを書く]
  b --> c[البداية من هنا]
  c -->|да| a
```

34 The new way to write shapes.

```mermaid
flowchart TD
    A@{ shape: cyl, label: "Database" }
    B@{ shape: diamond, label: "Is it full?" } --> A
    A e1@--> C@{ shape: doc, label: "Report" }
    e1@{ animate: true }
```

35 Words that hold signs of the language.

```mermaid
flowchart TD
    A["if (x[0] > 1) { return y; }"] --> B["a --> b"]
    B --> C[Cost: $5; or less]
    C --> D[50% done, 100% sure]
    D --> E["end"]
    E --> F[C:\Users\erek\hub]
```

36 A bottom to top flow with a back arrow.

```mermaid
flowchart BT
    disk[(Disk)] --> cache --> app
    app --> user([User])
    user -->|writes| disk
```

37 From right to left.

```mermaid
graph RL
    A[Final] --> B[Draft]
    B --> C[Notes]
    C --> D{Idea?}
```

38 Long lines in a tight graph.

```mermaid
flowchart LR
    subgraph ingest [Ingest]
        k[Kafka] --> f[Flink job that joins the clicks with the views in windows of five minutes]
    end
    subgraph store [Storage]
        ice[(Iceberg tables)]
        ch[(ClickHouse)]
    end
    subgraph serve [Serving]
        api2[Query API]
        dash[Dashboards]
        alerts[Alerts]
    end
    f --> ice
    f --> ch
    ice -->|compaction every night| ice
    ch --> api2
    ice --> api2
    api2 --> dash
    api2 --> alerts
    alerts -.->|page someone| k
```

39 A retry with everything joined to everything.

```mermaid
graph TD
    a --> b & c & d
    b --> e & f
    c --> e & f
    d --> e & f & a
    e --> g
    f --> g
    g --> a
```

40 Loose boxes and groups without arrows.

```mermaid
flowchart TB
    subgraph Phase1["Phase 1: Foundation"]
        A1[Auth]
        A2[Storage]
        A3[Audit]
    end
    subgraph Phase2["Phase 2: Agents"]
        B1[MCP]
        B2[Board]
    end
    subgraph Phase3["Phase 3: Polish"]
        C1[Widgets]
        C2[Themes]
        C3[Mobile]
        C4[Docs]
        C5[Help]
        C6[Search]
        C7[Undo]
    end
    Phase1 --> Phase2 --> Phase3
```

41 Malware analysis, as in a thesis.

```mermaid
flowchart TD
    S[Sample] --> ST[Static features<br/>imports, strings, entropy]
    S --> SB[Sandbox run]
    SB --> TR[(Trace)]
    ST --> H{Heuristics<br/>score ≥ 0.7}
    TR --> LLM[Agent reads the trace]
    LLM --> H
    H -->|benign| B1[/Report/]
    H -->|suspicious| Q[Quarantine]
    Q --> AN[Analyst]
    AN -->|label| FB[(Feedback set)]
    FB -.-> H
```

42 A git flow as a sequence with links that are left out.

```mermaid
sequenceDiagram
    participant W as Worker
    participant G as GitHub
    link W: Board @ https://example.com
    W->>G: push hub/next
    G->>G: checks<br/>(lint, tests)
    alt green
        G-->>W: merge to main
    else red
        G-->>W: first failing line
        W->>G: fix
    end
    destroy W
```

43 A state machine written without spaces around the colon.

```mermaid
stateDiagram
[*]-->Idle
Idle-->Listening:wake word
Listening-->Thinking:silence
Thinking-->Speaking:answer
Speaking-->Idle:done
Speaking-->Listening:interrupted
Idle: waits for its name
```

44 A flowchart with a group inside a group inside a group.

```mermaid
flowchart LR
    subgraph home [Home network]
        subgraph vlan10 [VLAN 10, servers]
            subgraph eg [eg-server]
                hub[AI Hub] --> pg[(Postgres)]
                swag[SWAG] --> hub
            end
            nas[(4 TB drive)]
        end
        subgraph vlan20 [VLAN 20]
            pc[funnypc]
            lap[laptop]
        end
    end
    cf((Cloudflare)) --> swag
    pc --> swag
    lap --> swag
    hub -->|backups, last 30| nas
```

45 One box.

```mermaid
flowchart TD
    A[Only this]
```

46 A wide fan with words on every arrow.

```mermaid
graph TD
    R[Router] -->|/api| A[API]
    R -->|/remote| B[Remote]
    R -->|/oauth| C[OAuth]
    R -->|/scim| D[SCIM]
    R -->|/trackers| E[Trackers]
    R -->|/static| F[Static files]
    R -->|everything else| G[404]
```

47 A user journey through a shop with arrows back over several levels.

```mermaid
flowchart TD
    home[Home page] --> search[Search]
    search --> list[Results]
    list --> item[Product page]
    item --> cart[Cart]
    cart --> check[Checkout]
    check --> pay{Paid?}
    pay -->|yes| thanks[Thank you]
    pay -->|no| check
    item --> list
    cart --> home
    list --> search
    thanks --> home
```

48 A data model with an interface, enums and cards in quotes.

```mermaid
classDiagram
    class OrderStatus {
        <<enumeration>>
        NEW
        PAID
        SHIPPED
    }
    class Order {
        +UUID id
        +OrderStatus status
        +List~Line~ lines
        +total() Money
    }
    class Line { +int qty }
    Order "1" *-- "1..*" Line : lines
    Order --> OrderStatus
    Customer "1" o-- "*" Order
    PaymentGateway <|.. Stripe
    PaymentGateway <|.. PayPal
    Order ..> PaymentGateway : charges
```
