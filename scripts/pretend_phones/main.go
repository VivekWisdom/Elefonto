// Pretend phones. PUT /number/<digits> {"does","ring","says":[wav files],"record","hang_up"} says what the next
// call to that number meets. GET /number/<digits> tells what happened. Nothing here can ring a real phone.
package main

import (
	"context"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"

	"github.com/emiago/diago"
	"github.com/emiago/diago/audio"
	"github.com/emiago/sipgo"
)

type Phone struct {
	Does    string   `json:"does"` // answers, busy, off, rings, rejects
	Ring    float64  `json:"ring"`
	Says    []string `json:"says"`
	First   bool     `json:"first"` // speaks before the caller, like a recording that answers
	Record  string   `json:"record"`
	HangUp  bool     `json:"hang_up"` // once everything is said
	mu      sync.Mutex
	Events  []Event `json:"events"`
	Turns   int     `json:"turns"` // of the other side, that it heard end
	started time.Time
}
type Event struct {
	At   float64 `json:"at"`
	What string  `json:"what"`
}

func (p *Phone) note(what string) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.Events = append(p.Events, Event{time.Since(p.started).Seconds(), what})
}

var phones sync.Map

func pcm(file string) []int16 {
	b, err := os.ReadFile(file)
	if err != nil {
		panic(err)
	}
	b = b[44:]
	out := make([]int16, len(b)/2)
	for i := range out {
		out[i] = int16(binary.LittleEndian.Uint16(b[2*i:]))
	}
	return out
}
func save(file string, ch ...[]int16) {
	n := 0
	for _, c := range ch {
		n = max(n, len(c))
	}
	f, _ := os.Create(file)
	defer f.Close()
	k := len(ch)
	h := func(v any) { binary.Write(f, binary.LittleEndian, v) }
	f.WriteString("RIFF")
	h(uint32(36 + n*2*k))
	f.WriteString("WAVEfmt ")
	h(uint32(16))
	h(uint16(1))
	h(uint16(k))
	h(uint32(8000))
	h(uint32(16000 * k))
	h(uint16(2 * k))
	h(uint16(16))
	f.WriteString("data")
	h(uint32(n * 2 * k))
	all := make([]int16, n*k)
	for c := range ch {
		for i, v := range ch[c] {
			all[i*k+c] = v
		}
	}
	h(all)
}
func loud(x []int16) bool {
	s := 0.0
	for _, v := range x {
		s += float64(v) * float64(v)
	}
	return len(x) > 0 && s/float64(len(x)) > 250*250
}

func call(d *diago.DialogServerSession) {
	number := d.ToUser()
	v, ok := phones.Load(strings.TrimPrefix(number, "+"))
	d.Trying()
	if !ok {
		d.Respond(404, "No such number", nil)
		return
	}
	p := v.(*Phone)
	p.mu.Lock()
	p.started = time.Now()
	p.mu.Unlock()
	p.note("rung")
	switch p.Does {
	case "busy":
		d.Respond(486, "Busy Here", nil)
		return
	case "off":
		d.Respond(480, "Temporarily Unavailable", nil)
		return
	case "rings":
		d.Ringing()
		<-d.Context().Done()
		p.note("stopped ringing")
		return
	case "rejects":
		d.Ringing()
		time.Sleep(time.Second)
		d.Respond(603, "Decline", nil)
		return
	}
	d.Ringing()
	select {
	case <-time.After(time.Duration(p.Ring * float64(time.Second))):
	case <-d.Context().Done():
		p.note("stopped ringing")
		return
	}
	m, err := d.Answer(diago.AnswerOptions{})
	if err != nil {
		p.note("answering failed: " + err.Error())
		return
	}
	p.note("picked up")
	up := time.Now()
	var rp, wp diago.MediaProps
	r, err := m.AudioReader(diago.WithAudioReaderMediaProps(&rp))
	if err != nil {
		p.note(err.Error())
		return
	}
	w, err := m.AudioWriter(diago.WithAudioWriterMediaProps(&wp))
	if err != nil {
		p.note(err.Error())
		return
	}
	p.note(fmt.Sprintf("codec %s", rp.Codec.Name))
	alaw := rp.Codec.PayloadType == 8
	var mu sync.Mutex
	var heard, said []int16
	quiet, spoke := 0, false
	go func() {
		b, lpcm := make([]byte, 1500), make([]byte, 3000)
		for {
			n, err := r.Read(b)
			if err != nil {
				return
			}
			var k int
			if alaw {
				k, _ = audio.DecodeAlawTo(lpcm, b[:n])
			} else {
				k, _ = audio.DecodeUlawTo(lpcm, b[:n])
			}
			x := make([]int16, k/2)
			for i := range x {
				x[i] = int16(binary.LittleEndian.Uint16(lpcm[2*i:]))
			}
			mu.Lock()
			if at := int(time.Since(up).Seconds()*8000) - len(x); at > len(heard)+1600 {
				heard = append(heard, make([]int16, at-len(heard))...)
			}
			heard = append(heard, x...)
			if loud(x) {
				if !spoke {
					p.note("they speak")
				}
				spoke, quiet = true, 0
			} else {
				quiet += len(x)
			}
			mu.Unlock()
		}
	}()
	next, playing := 0, []int16(nil)
	tick := time.NewTicker(20 * time.Millisecond)
	defer tick.Stop()
	ends := 0
loop:
	for {
		select {
		case <-d.Context().Done():
			break loop
		case <-tick.C:
		}
		mu.Lock()
		if len(playing) == 0 && spoke && quiet > 6400 { // 0.8 s after they have finished
			spoke = false
			p.mu.Lock()
			p.Turns++
			p.mu.Unlock()
			p.note("they finished")
			if next < len(p.Says) {
				if p.Says[next] != "" {
					playing = pcm(p.Says[next])
					p.note("answers")
				}
				next++
			}
		}
		if p.First && next == 0 && len(p.Says) > 0 {
			playing = pcm(p.Says[0])
			next = 1
			p.note("answers")
		}
		frame := make([]int16, 160)
		if len(playing) > 0 {
			n := copy(frame, playing)
			playing = playing[n:]
			if len(playing) == 0 {
				spoke = false
				quiet = 0
				p.note("has answered")
			}
		}
		if p.HangUp && next == len(p.Says) && len(playing) == 0 {
			ends++
		}
		said = append(said, frame...)
		mu.Unlock()
		if ends > 25 {
			p.note("hangs up")
			d.Hangup(context.Background())
			break loop
		}
		lp, out := make([]byte, 320), make([]byte, 160)
		for i, v := range frame {
			binary.LittleEndian.PutUint16(lp[2*i:], uint16(v))
		}
		if alaw {
			audio.EncodeAlawTo(out, lp)
		} else {
			audio.EncodeUlawTo(out, lp)
		}
		if _, err := w.Write(out); err != nil {
			break loop
		}
	}
	p.note("over")
	if p.Record != "" {
		mu.Lock()
		save(p.Record, heard, said)
		mu.Unlock()
		p.note("saved")
	}
}

func main() {
	http.HandleFunc("/number/", func(w http.ResponseWriter, r *http.Request) {
		n := strings.TrimPrefix(r.URL.Path, "/number/")
		if r.Method == "PUT" {
			p := &Phone{Ring: 2}
			if err := json.NewDecoder(r.Body).Decode(p); err != nil {
				http.Error(w, err.Error(), 400)
				return
			}
			phones.Store(n, p)
			return
		}
		if v, ok := phones.Load(n); ok {
			p := v.(*Phone)
			p.mu.Lock()
			json.NewEncoder(w).Encode(p)
			p.mu.Unlock()
			return
		}
		http.NotFound(w, r)
	})
	go http.ListenAndServe(os.Args[1], nil)
	var port int
	fmt.Sscan(os.Args[2], &port)
	ua, _ := sipgo.NewUA()
	dg := diago.NewDiago(ua, diago.WithTransport(diago.Transport{Transport: "udp", BindHost: "127.0.0.1", BindPort: port}))
	fmt.Println(dg.Serve(context.Background(), call))
}
