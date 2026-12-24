"""The bands a job can be asked for: name -> from, to, and where in it one usually wants to be, all MHz. Ham bands of the USA, CB, and what lies inside 1 to 54 MHz.

Code written by Anthropic's Claude Opus.
"""
BANDS = {
    "160 M": (1.8, 2.0, 1.9), "80 M": (3.5, 4.0, 3.75), "60 M": (5.33, 5.407, 5.357), "40 M": (7.0, 7.3, 7.15), "30 M": (10.1, 10.15, 10.125), "20 M": (14.0, 14.35, 14.175), "17 M": (18.068, 18.168, 18.118),
    "15 M": (21.0, 21.45, 21.225), "12 M": (24.89, 24.99, 24.94), "CB": (26.965, 27.405, 27.185), "10 M": (28.0, 29.7, 28.4), "6 M": (50.0, 54.0, 51.0),
}
