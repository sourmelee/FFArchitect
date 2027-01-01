import javax.sound.midi.*;
import javax.sound.sampled.*;
import com.sun.media.sound.AudioSynthesizer;
import java.io.*;
import java.util.*;

/** Offline playback of the user's exported MIDI sequences. No generated notes. */
class MobileAudio {
    record E(long tick, MidiMessage msg) {}
    static void render(File in, File out) throws Exception {
        Sequence seq = MidiSystem.getSequence(in);
        if (seq.getDivisionType()!=Sequence.PPQ) throw new IOException("Expected PPQ");
        List<E> events = new ArrayList<>();
        for (Track track:seq.getTracks()) for (int i=0;i<track.size();i++) {
            var e=track.get(i);
            events.add(new E(e.getTick(), e.getMessage()));
        }
        events.sort(Comparator.comparingLong(E::tick));
        AudioSynthesizer synth=(AudioSynthesizer)MidiSystem.getSynthesizer();
        AudioFormat fmt=new AudioFormat(44100,16,2,true,false);
        try (AudioInputStream audio=synth.openStream(fmt,Map.of("reverb",false,"chorus",false))) {
            if (synth.getLoadedInstruments().length==0) throw new IOException("Missing GM soundbank");
            Receiver rec=synth.getReceiver();
            long previous=0,tempo=500000,units=0;
            for(E e:events){
                units+=(e.tick-previous)*tempo;
                previous=e.tick;
                if(e.msg instanceof MetaMessage meta){
                    if(meta.getType()==81){
                        byte[] b=meta.getData();
                        tempo=(b[0]&255)*65536+(b[1]&255)*256+(b[2]&255);
                    }
                } else rec.send(e.msg,units/seq.getResolution());
            }
            long duration=units/seq.getResolution();
            if (duration<=0 || duration>600_000_000L) throw new IOException("Unexpected duration "+duration);
            long frames=(duration+(in.getName().contains("__bgm_") ? 0 : 300000))*44100/1000000;
            try(AudioInputStream part=new AudioInputStream(audio,fmt,frames)){
                AudioSystem.write(part,AudioFileFormat.Type.WAVE,out);
            }
        } finally {synth.close();}
    }
    public static void main(String[] args) throws Exception {
        File folder=new File(args[0]);
        for(String line:java.nio.file.Files.readAllLines(new File(folder,"jobs.txt").toPath())){
            String[] fields=line.split("\\t");
            render(new File(fields[1]),new File(folder,fields[0]+".wav"));
            System.out.println(fields[0]);
        }
    }
}
