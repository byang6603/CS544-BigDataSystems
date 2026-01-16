#!/bin/bash

git clone https://git.doit.wisc.edu/cdis/cs/courses/cs544/misc/calculator.git

cd calculator

git fetch --all

echo "Summarize the following code diff:" > prompt.txt

git diff main origin/fix >> prompt.txt

cd ..

ollama serve &> ollama_log.txt &

sleep 5

cat calculator/prompt.txt | ollama run gemma:2b

rm -rf calculator

