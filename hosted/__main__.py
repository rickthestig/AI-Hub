"""The hosted service from a terminal: python -m hosted <command> (docs/hosted-hub.md, Running it). Needs AI_HOSTED=1."""
import argparse, json, sys
from hosted import config

def main(argv=None):
 ap=argparse.ArgumentParser(prog='python -m hosted',description='Run and manage the hosted hub for teams (off unless AI_HOSTED=1).')
 sub=ap.add_subparsers(dest='cmd',required=True)
 sub.add_parser('serve',help='Run the sign-up site and operator API (127.0.0.1 unless the owner makes it public)')
 sub.add_parser('teams',help='List teams')
 a=sub.add_parser('team-add',help='Make a team (prints its setup code once)')
 a.add_argument('slug'); a.add_argument('name'); a.add_argument('owner_email'); a.add_argument('--plan',default=None); a.add_argument('--no-start',action='store_true')
 for name in ('suspend','resume','close','start'):
  p=sub.add_parser(name,help=f'{name.capitalize()} a team'); p.add_argument('team')
  if name=='suspend': p.add_argument('--reason',default='')
 p=sub.add_parser('purge',help='Delete a closed team for good'); p.add_argument('team'); p.add_argument('--confirm',required=True,help='the team address again')
 p=sub.add_parser('plan',help="Change a team's plan"); p.add_argument('team'); p.add_argument('plan')
 p=sub.add_parser('invite',help='Make an invite code'); p.add_argument('--note',default=''); p.add_argument('--plan',default=''); p.add_argument('--uses',type=int,default=1); p.add_argument('--days',type=int,default=14)
 p=sub.add_parser('signup-mode',help='closed, invite or open'); p.add_argument('mode'); p.add_argument('--approval',choices=['on','off'])
 sub.add_parser('refresh',help="Read every team's usage and rewrite its limits")
 sub.add_parser('operator-token',help='Print the operator token (made if missing)')
 sub.add_parser('rotate-operator-token',help='Make a new operator token')
 args=ap.parse_args(argv)
 if not config.on(): print('Hosted mode is off: set AI_HOSTED=1',file=sys.stderr); return 2
 from hosted import front, registry, signup, teams, usage
 if args.cmd=='serve':
  import uvicorn
  uvicorn.run(front.make_app(),host=config.bind(),port=config.port(),proxy_headers=config.trust_proxy(),access_log=False); return 0
 if args.cmd=='operator-token': print(front.operator_token()); return 0
 if args.cmd=='rotate-operator-token': print(front.rotate_operator_token()); return 0
 if args.cmd=='refresh': print(usage.refresh_all(record=True),'teams read'); return 0
 actor='cli'
 with registry.connect() as c:
  if args.cmd=='teams': out={'teams':teams.listing(c)}
  elif args.cmd=='team-add':
   t,code=teams.create(c,args.name,args.slug,args.owner_email,actor,args.plan,start=not args.no_start); out={'team':teams.public(t),'setup_code':code}
  elif args.cmd=='suspend': out=teams.public(teams.suspend(c,args.team,args.reason,actor))
  elif args.cmd=='resume': out=teams.public(teams.resume(c,args.team,actor))
  elif args.cmd=='close': out=teams.public(teams.close(c,args.team,actor))
  elif args.cmd=='start': out={'note':teams.start(c,args.team,actor)}
  elif args.cmd=='purge': out={'purged':teams.purge(c,args.team,args.confirm,actor)}
  elif args.cmd=='plan': out=teams.public(teams.change_plan(c,args.team,args.plan,actor))
  elif args.cmd=='invite': out={'code':signup.make_invite(c,actor,args.note,args.plan,args.uses,args.days)}
  elif args.cmd=='signup-mode': out=signup.set_mode(c,args.mode,actor,None if args.approval is None else args.approval=='on')
 print(json.dumps(out,indent=1,default=str)); return 0

if __name__=='__main__': sys.exit(main())
