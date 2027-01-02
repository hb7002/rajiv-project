"use strict";

// Names of people and places in Hindi and Marathi.
// One value is used for both languages. Two values mean [Hindi, Marathi].
// A name that is not in this list is shown exactly as the farmer typed it. We never guess a spelling.
window.AgriNames = {
  places: {
    "Akola": "अकोला", "Amravati": "अमरावती", "Aurangabad": "औरंगाबाद", "Beed": "बीड", "Bhandara": "भंडारा",
    "Buldhana": "बुलढाणा", "Chandrapur": ["चंद्रपुर", "चंद्रपूर"], "Chhatrapati Sambhajinagar": ["छत्रपति संभाजीनगर", "छत्रपती संभाजीनगर"],
    "Dharashiv": "धाराशिव", "Dhule": ["धुले", "धुळे"], "Gadchiroli": ["गढ़चिरौली", "गडचिरोली"], "Gondia": "गोंदिया",
    "Hingoli": "हिंगोली", "Jalgaon": ["जलगाँव", "जळगाव"], "Jalna": "जालना", "Kolhapur": ["कोल्हापुर", "कोल्हापूर"],
    "Latur": "लातूर", "Mumbai": "मुंबई", "Mumbai City": "मुंबई शहर", "Mumbai Suburban": "मुंबई उपनगर",
    "Nagpur": ["नागपुर", "नागपूर"], "Nanded": ["नांदेड़", "नांदेड"], "Nandurbar": "नंदुरबार", "Nasik": "नाशिक",
    "Osmanabad": "उस्मानाबाद", "Palghar": "पालघर", "Parbhani": "परभणी", "Raigad": ["रायगढ़", "रायगड"],
    "Ratnagiri": "रत्नागिरी", "Sangli": "सांगली", "Satara": ["सतारा", "सातारा"], "Sindhudurg": "सिंधुदुर्ग",
    "Thane": "ठाणे", "Wardha": "वर्धा", "Washim": ["वाशिम", "वाशीम"], "Yavatmal": ["यवतमाल", "यवतमाळ"],
    "Vashi New Mumbai": "वाशी, नवी मुंबई", "Vadali Bhoi": ["वडालीभोई", "वडाळीभोई"]
  },
  people: {
    "Aarti": "आरती", "Ajay": "अजय", "Ajit": "अजित", "Akash": "आकाश", "Amit": "अमित", "Amol": "अमोल", "Anand": "आनंद",
    "Anant": "अनंत", "Anil": "अनिल", "Anita": "अनिता", "Anjali": "अंजली", "Anna": "अण्णा", "Aruna": "अरुणा", "Arun": "अरुण",
    "Asha": "आशा", "Ashok": "अशोक", "Baban": "बबन", "Balasaheb": "बाळासाहेब", "Bhausaheb": "भाऊसाहेब", "Brijesh": "बृजेश",
    "Chandrakant": "चंद्रकांत", "Dattatray": "दत्तात्रय", "Deepak": "दीपक", "Dilip": "दिलीप", "Ganesh": "गणेश", "Gautam": "गौतम",
    "Geeta": "गीता", "Gopal": "गोपाल", "Hemant": "हेमंत", "Jyoti": "ज्योती", "Kailas": "कैलास", "Kavita": "कविता", "Kiran": "किरण",
    "Krishna": "कृष्णा", "Kumar": "कुमार", "Lata": "लता", "Laxmi": "लक्ष्मी", "Mahesh": "महेश", "Mangesh": "मंगेश", "Manisha": "मनीषा",
    "Manoj": "मनोज", "Maruti": "मारुती", "Meena": "मीना", "Milind": "मिलिंद", "Mohan": "मोहन", "Mukesh": "मुकेश", "Nanda": "नंदा",
    "Narayan": "नारायण", "Nilesh": "निलेश", "Nitin": "नितीन", "Pandurang": "पांडुरंग", "Pooja": "पूजा", "Prakash": "प्रकाश",
    "Pramod": "प्रमोद", "Prashant": "प्रशांत", "Priya": "प्रिया", "Radha": "राधा", "Rahul": "राहुल", "Raj": "राज", "Rajendra": "राजेंद्र",
    "Rajesh": "राजेश", "Rajiv": "राजीव", "Rakesh": "राकेश", "Ram": "राम", "Ramesh": "रमेश", "Ravi": "रवी", "Ravindra": "रवींद्र", "Rekha": "रेखा",
    "Rohit": "रोहित", "Sachin": "सचिन", "Sagar": "सागर", "Sandeep": "संदीप", "Sandip": "संदीप", "Sangita": "संगीता", "Sanjay": "संजय",
    "Santosh": "संतोष", "Sarika": "सारिका", "Savita": "सविता", "Seema": "सीमा", "Shankar": "शंकर", "Shanta": "शांता", "Sharad": "शरद",
    "Shivaji": "शिवाजी", "Shobha": "शोभा", "Shubham": "शुभम", "Sita": "सीता", "Sneha": "स्नेहा", "Subhash": "सुभाष", "Sudhir": "सुधीर",
    "Sunil": "सुनील", "Sunita": "सुनीता", "Suresh": "सुरेश", "Surekha": "सुरेखा", "Sushma": "सुषमा", "Swati": "स्वाती", "Tukaram": "तुकाराम",
    "Usha": "उषा", "Vaishali": "वैशाली", "Vandana": "वंदना", "Vijay": "विजय", "Vikas": "विकास", "Vilas": "विलास", "Vinod": "विनोद",
    "Vishal": "विशाल", "Vitthal": "विठ्ठल", "Yogesh": "योगेश",
    "Bhosale": "भोसले", "Chavan": "चव्हाण", "Deshmukh": "देशमुख", "Deshpande": "देशपांडे", "Gaikwad": "गायकवाड",
    "Gupta": "गुप्ता", "Jadhav": "जाधव", "Joshi": "जोशी", "Kadam": "कदम", "Kale": ["काले", "काळे"], "Kamble": "कांबळे", "Kulkarni": "कुलकर्णी",
    "Mahajan": "महाजन", "More": "मोरे", "Patil": ["पाटिल", "पाटील"], "Pawar": "पवार", "Sawant": "सावंत", "Sharma": "शर्मा",
    "Shelke": "शेळके", "Shinde": "शिंदे", "Singh": "सिंह", "Thakur": ["ठाकुर", "ठाकूर"], "Verma": "वर्मा", "Wagh": "वाघ", "Yadav": "यादव"
  }
};
