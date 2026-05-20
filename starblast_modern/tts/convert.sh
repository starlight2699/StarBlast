#!/bin/bash
mkdir -p /tmp/starblast_mp3
rm -f /tmp/starblast_mp3/*
for f in /var/lib/asterisk/sounds/starblast/*.ul; do
  filename=$(basename "$f" .ul)
  sox -t ul -r 8000 -c 1 "$f" "/tmp/starblast_mp3/${filename}.mp3"
done
tar -czvf /tmp/starblast_mp3.tar.gz -C /tmp starblast_mp3
