# Aider usage

### Q1. What ideas did Aider have for reading the addresses.csv.gz file, and why did you select the approach that you did?

```
Aider gave me 3 options to choose from: using gzip.open with csv.DictReader, using  gzip.open with csv.reader, and using the built in pandas read_csv function and specifying a "gzip" compression. I decided to use the first option (gzip.open with csv.DictReader) because it is the most readable since columns can be accessed using row names instead of indices like the second option would. This would result in clearer and more understandable code. It is also more memory aware since it only reads in the file one line at a time instead of creating an entire dataframe like pandas would.
```

### Q2. When you asked Aider to generate a test program to make sure your part 1 is correct, what exactly was the test program evaluating?

```
The test program checks many things. First it checks to see if the client can actually connect to the server on localhost:5000. Then is checks whether the client can make a LookupPropertyRequest with the correct fields specified in the proto file(zip and limit) and serialize the data so the data can be securely sent to the server. Next, the server recieved the request, deserializes it, processes the request, generates a LookupPropertyResponse, serializes its response, and then sends it back to the client for to then be deserialized by the client. The test then checks to see if the LookupByZip method is callable, and if so it prints up to {limit} addresses with the specified zipcode. 
```

### Q3. What suggestions did Aider have for improving the efficiency of your code, and did you agree with them?

```
I am currently implementing the LRU cache with a deque and a dictionary. Aider mentioned how poping an element from a deque actually takes O(N) time. One suggestion it provided was instead of using a deque, I could instead use an ordered dictionary so that the put and get operations take constant time instead of O(N) time. I would agree with these changes if my cache size scaled up but for this project the cache size is strictly set to 3 so making this change would not be necessary. If the cache size was not strictly set to a small number like 3 however, I would implement these changes to reduce cache lookup times.
```

Agreeing doesn't mean you actually have to do them for this project (you just think they would be good ideas if this were a real project.
