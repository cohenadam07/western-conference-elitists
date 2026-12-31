import numpy as np
TOP={'23':'SEC','7':'Big Ten','8':'Big 12','2':'ACC','4':'Big East'}      # and the Pac-12 (21) through 2023-24
LV=[1,-4.75,-10]          # the rest by league average rating: 2 = 1 and up, 3 = -4.75 to 1, 4 = -10 to -4.75, 5 = under -10
def top5(y): return list(TOP)+(['21'] if y<2024 else [])
def lv(x,conf,y):
    t=np.array([str(c) in TOP or (str(c)=='21' and yy<2024) for c,yy in zip(conf,y)]); return np.where(t,1,2+np.sum(np.asarray(x)[:,None]<np.array(LV),axis=1))
