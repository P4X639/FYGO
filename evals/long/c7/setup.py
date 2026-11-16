import random
r = random.Random(77)
with open("evenements.csv", "w") as f:
    f.write("debut,fin,utilisateur\n")
    t = 0
    for i in range(150000):
        t += r.randint(0, 3)
        f.write(f"{t},{t + r.randint(1, 400)},u{r.randint(1, 20000)}\n")
