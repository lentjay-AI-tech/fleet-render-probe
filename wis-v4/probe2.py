
import subprocess
for args in [[],["--extractor-args","youtube:player_client=tv"],["--extractor-args","youtube:player_client=ios"],
             ["--extractor-args","youtube:player_client=android"],["--extractor-args","youtube:player_client=web_safari"],
             ["--extractor-args","youtube:player_client=mweb"],["--extractor-args","youtube:player_client=tv_embedded"]]:
    r=subprocess.run(["yt-dlp","--no-playlist","--print","%(id)s %(duration)s",*args,
                      "https://www.youtube.com/watch?v=0uf-PgW7rqE"],capture_output=True,text=True)
    print(args,"rc",r.returncode,(r.stdout+r.stderr)[-500:],flush=True)
