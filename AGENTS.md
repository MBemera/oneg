The native editor is Blood 0.0.19. Build with blood build --release --opt z -o oneg.
Run blood check, blood test, blood lint, rebuild, then python3 smoke.py.
Blood modules in namespace oneg: main.blood, cli.blood, project.blood, probe.blood, render.blood, sys.blood, sheet.blood, detect.blood, fit.blood, graphics.blood, sanguine.blood.
Keep project fields consistent across project.blood, render.blood, graphics.blood, workflow.py, studio.html, agent.py and README.
Use workflow.py for shared Python binary lookup, media path checks and error formatting.
Use skills/oneg-edit for editing, skills/oneg-graphics for motion design and skills/oneg-baku for 3D.
Use fresh output filenames. Keep user footage and credentials out of Git.
See skills/oneg-review for MCP proposals and export verification.
