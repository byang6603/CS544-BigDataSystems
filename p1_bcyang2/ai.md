# AI Usage in Part 2

### Q1. What prompt did you use to generate the initial Dockerfile? (1 point)

```
Build me a docker file that can be built like this:

docker build -f Dockerfile.ollama -t p1-ollama .



How do I install, run and prompt ollama.



Once you finish this start from the latest version of ubuntu and inside the image you should have ollama installed with "gemma3:1b" already pulled.
```

### Q2. What contents for the Dockerfile did in initially suggest? (2 points)

```
I prompted for the Dockerfile to contain the latest version of ubuntu and ollama installed with gemma3:1b
```

### Q3. Was there anything in the recommended file that was unusual, new to you, or not taught in class? (3 points)

* Something that was not taught in class was the EXPOSE keyword.
* More cases... (optional)

### Q4. For the example you gave above, how did you verify what Gemini suggested is correct? (4 points)


I verified what the EXPOSE keyword did by first asking Gemini what the EXPOSE keyword does. Once I have a basic understanding of how the expose keyword did, I created a Dockerfile called Dockerfile.example that had the base image for a webserver. Then I exposed port 80 of this container. Once I had my simple Dockerfile ready, I built the Dockerfile into an image and ran the image as a container on port 8080 on my virtual machine. When I checked docker ps I could see that port 8080 of my virtual machine was connected to port 80 of the container through TCP. Then when I curl'd into http://localhost:8080 I saw the basic HTML for the nginx interface. After playing around with these containers I can verify that EXPOSE allows you to specify which port of you container you would like to make avavailable to make a connection to.

### Q5. What is something that you had to fix or simplify about Gemini's original output? (4 points)

The original image that I got from docker had a problem where the RUN command to install Ollama was separate rfom the RUN command to pull the model. Because of this I was getting an error saying "Error: ollama server not responding - could not connect to ollama server, run 'ollama serve' to start it". To fix this I combined the startup of the server and the model pull into a single RUN command where I first start tthe server, sleep for 5 seconds so that the server has time to come online, and then call ollama pull gemma:3:1b for the pull command to connect and download the model.

### Q6. After building the image, how did you verify the resulting Docker image works as intended? (6 points)

After building the image, I ran the image as a container, mapping a port on my virtual machine to the container port speficied by the Dockerfile. Once the container was running I executed the command "ollama run gemma3:1b" on the docker container, allowing me to communicate with the gemma3:1b model.
Details here...
