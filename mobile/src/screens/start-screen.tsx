import Constants from "expo-constants";
import { useEffect, useState } from "react";
import { BackHandler, StyleSheet, TextInput } from "react-native";
import { codeIn, connectCode } from "../logic/links";
import { Logo } from "../logo";
import { services } from "../services";
import { Button, color, Line, Notice, Screen, Title, useWords } from "../ui";

/**
 * Before anyone is connected: an account with the website's screens, or a link from someone else.
 * Links open the app by themselves; pasting is for when they don't.
 */
export function StartScreen({
  onUseApp,
  onCode,
  onInvite,
}: {
  onUseApp: () => void;
  onCode: (code: string) => void;
  /** From another account, which the website's own page answers. */
  onInvite: (code: string) => void;
}) {
  const t = useWords();
  const [pasting, setPasting] = useState(false);
  const [text, setText] = useState("");
  const [wrong, setWrong] = useState(false);

  useEffect(() => {
    if (!pasting) return;
    const back = BackHandler.addEventListener("hardwareBackPress", () => {
      setPasting(false);
      return true;
    });
    return () => back.remove();
  }, [pasting]);

  function goOn() {
    const invited = connectCode(text, services.scheme, services.site);
    const code = codeIn(text);
    if (invited) onInvite(invited);
    else if (code) onCode(code);
    else setWrong(true);
  }

  if (!pasting) {
    return (
      <Screen
        foot={
          <>
            <Button onPress={onUseApp}>{t.useApp}</Button>
            <Button kind="plain" onPress={() => setPasting(true)}>
              {t.haveCode}
            </Button>
          </>
        }
      >
        <Logo state="calm" />
        <Title>{Constants.expoConfig?.name ?? ""}</Title>
        <Line quiet>{Constants.expoConfig?.version ?? ""}</Line>
      </Screen>
    );
  }

  return (
    <Screen
      foot={
        <>
          {wrong && <Notice>{t.badLink}</Notice>}
          <TextInput
            value={text}
            onChangeText={(next) => {
              setText(next);
              setWrong(false);
            }}
            onSubmitEditing={goOn}
            accessibilityLabel={t.paste}
            placeholder={t.paste}
            placeholderTextColor={color.muted}
            autoCapitalize="none"
            autoCorrect={false}
            style={look.input}
          />
          <Button onPress={goOn} disabled={!text.trim()}>
            {t.goOn}
          </Button>
          <Button kind="plain" onPress={() => setPasting(false)}>
            {t.back}
          </Button>
        </>
      }
    >
      <Logo state="calm" />
      <Title>{t.openLink}</Title>
    </Screen>
  );
}

const look = StyleSheet.create({
  input: {
    minHeight: 64,
    borderWidth: 2,
    borderColor: color.muted,
    borderRadius: 16,
    paddingHorizontal: 20,
    fontSize: 20,
    color: color.foreground,
    backgroundColor: "#fff",
  },
});
